"""First-run graphical and CLI setup for SIPA 0.76.4.

An existing database is only inspected, never migrated, stamped or seeded.
"""
import getpass
import hashlib
import hmac
import json
import shutil
from datetime import timezone
import os
import sqlite3
from pathlib import Path

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from db_settings import CONFIG, DEFAULT, database_url, save_settings, test_connection
from password_policy import valid_password, PASSWORD_RULE

from alembic.config import Config
from alembic.script import ScriptDirectory
EXPECTED_REVISION = ScriptDirectory.from_config(Config(str(Path(__file__).resolve().parent / 'alembic.ini'))).get_current_head()
REQUIRED_COLUMNS = {
    'users': {'id','username','salt','password_hash','role','active','must_change_password','failed_attempts','locked_until'},
    'attivita_economiche': {'id','nome','numero_fascicolo','tipologia','titolare','pec','indirizzo','descrizione',
                            'note','data_inizio','protocollo_inizio','note_riscontro_inizio',
                            'data_cessazione','protocollo_cessazione','note_riscontro_cessazione',
                            'data_sospensione_inizio','data_sospensione_fine'},
    'audit_events': {'id','created_at','actor','action','target','details','previous_hash','entry_hash'},
    'permissions': {'code','description'},
    'role_permissions': {'role','permission_code'},
    'login_throttle': {'identifier','failures','blocked_until'},
}

WARNING = ('SQLite è adatto a installazioni locali. Non è consigliato utilizzare il file '
           'su condivisioni di rete (SMB/NAS) o con più postazioni concorrenti: '
           'per SIPA multiutente utilizzare PostgreSQL.')


def _engine(values, *, readonly=False):
    values = dict(values)
    if values['driver'] == 'sqlite':
        path = Path(values['sqlite_path']).expanduser().resolve()
        if readonly:
            # mode=ro prevents SQLite from creating or changing the database.
            return create_engine('sqlite+pysqlite://', creator=lambda: sqlite3.connect(f'file:{path.as_posix()}?mode=ro', uri=True), pool_pre_ping=True)
        return create_engine(URL.create('sqlite', database=str(path)), pool_pre_ping=True)
    from credential_store import get_password
    password = values.get('_password') or get_password(values)
    url = URL.create('postgresql+psycopg', username=values['username'], password=password,
                     host=values['host'], port=int(values['port']), database=values['database'],
                     query={'sslmode': values['sslmode'], 'connect_timeout': '5'})
    return create_engine(url, pool_pre_ping=True)


def inspect_existing(values, username, password, audit_key_path=None):
    """Only SELECT and metadata reads; rejects incompatible DB without mutating it."""
    if values['driver'] == 'sqlite' and not Path(values['sqlite_path']).expanduser().is_file():
        raise ValueError('Il database SQLite indicato non esiste.')
    if values['driver'] != 'sqlite':
        test_connection(values)
    # No database/security imports: these modules create a global engine on import.
    from sqlalchemy import inspect as sa_inspect
    engine = _engine(values, readonly=(values['driver'] == 'sqlite'))
    try:
        with engine.connect() as conn:
            if values['driver'] == 'postgresql':
                conn.exec_driver_sql('SET TRANSACTION READ ONLY')
            names = set(sa_inspect(conn).get_table_names())
            # La revisione viene letta PRIMA delle colonne della versione attuale:
            # un archivio vecchio è per definizione privo di alcune tabelle/colonne.
            if not {'users', 'alembic_version', 'audit_events'}.issubset(names):
                raise ValueError('Non sembra un database SIPA versionato valido.')
            rev = conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one_or_none()
            if rev != EXPECTED_REVISION:
                raise ValueError(f'Revisione incompatibile: database {rev or "non versionato"}, SIPA richiede {EXPECTED_REVISION}. '
                                 'Effettuare l’aggiornamento amministrativo sul server, non su questo client.')
            required = set(REQUIRED_COLUMNS)
            missing = required - names
            if missing:
                raise ValueError('Schema incompleto, mancano tabelle: ' + ', '.join(sorted(missing)))
            for table, needed in REQUIRED_COLUMNS.items():
                columns = {x['name'] for x in sa_inspect(conn).get_columns(table)}
                if needed - columns:
                    raise ValueError(f'Colonne mancanti in {table}: {sorted(needed - columns)}')
            total = conn.execute(text('SELECT count(*) FROM users')).scalar_one()
            if total < 1:
                raise ValueError('Database privo di utenti: collegamento annullato.')
            # Explicit administrative credential check without writing throttle/audit rows.
            record = conn.execute(text('SELECT salt, password_hash, active, role FROM users WHERE username=:name'),
                                  {'name': username.strip()}).first()
            from hashlib import pbkdf2_hmac
            from hmac import compare_digest
            test_salt = bytes(record.salt) if record else bytes(16)
            candidate = pbkdf2_hmac('sha256', password.encode('utf-8'), test_salt, 600_000)
            if not (record and record.active and record.role == 'admin'
                    and compare_digest(candidate, bytes(record.password_hash))):
                raise ValueError('Credenziali amministrative non valide per il database esistente.')
            # Existing HMAC history requires the SAME audit key on every SIPA client.
            audit_count = conn.execute(text('SELECT count(*) FROM audit_events')).scalar_one()
            key_target = Path(__file__).resolve().parent / '.sipa_audit_key'
            key_file = Path(audit_key_path).expanduser().resolve() if audit_key_path else key_target
            if audit_count and not key_file.is_file():
                raise ValueError('È necessaria la chiave audit originale (.sipa_audit_key). '
                                 'Fornire il percorso del file proveniente dall’installazione già in uso.')
            if audit_count:
                key = key_file.read_bytes()
                if len(key) != 32:
                    raise ValueError('Chiave audit non valida.')
                prev = 'GENESIS'
                for row in conn.execute(text('SELECT id, created_at, actor, action, target, details, '
                                             'previous_hash, entry_hash FROM audit_events ORDER BY id')):
                    stamp = row.created_at
                    if isinstance(stamp, str):
                        from datetime import datetime
                        stamp = datetime.fromisoformat(stamp)
                    if stamp.tzinfo is None:
                        stamp = stamp.replace(tzinfo=timezone.utc)
                    payload = json.dumps([stamp.isoformat(), row.actor, row.action, row.target,
                                          row.details, prev], ensure_ascii=False)
                    check = hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()
                    if row.previous_hash != prev or not hmac.compare_digest(check, row.entry_hash):
                        raise ValueError('Chiave audit errata o catena audit non valida; collegamento interrotto.')
                    prev = row.entry_hash
            return {'revision': rev, 'users': total, 'tables': len(names),
                    'audit_key_source': str(key_file) if audit_count else None}
    finally:
        engine.dispose()


def create_new(values, username, password, *, allow_create_postgres=False):
    """Initialize empty database only; provision the first administrator."""
    if not username.strip() or len(username.strip()) > 80:
        raise ValueError('Nome amministratore non valido.')
    if not valid_password(password):
        raise ValueError(PASSWORD_RULE)
    values = dict(values)
    if values['driver'] == 'sqlite':
        p = Path(values['sqlite_path']).expanduser().resolve()
        if p.exists() and p.stat().st_size > 0:
            raise ValueError('Il file SQLite non è vuoto: scegliere “Collega esistente” oppure un nuovo percorso.')
        if not p.parent.is_dir():
            raise ValueError('La directory SQLite non esiste.')
    else:
        from pg_provision import check_database, create_database
        status = check_database(values)
        if not status['exists']:
            if not status['can_create']:
                raise PermissionError('Il database PostgreSQL non esiste e l’utente non ha CREATEDB. Contattare l’amministratore PostgreSQL.')
            if not allow_create_postgres:
                raise ValueError('Il database PostgreSQL non esiste. SIPA può crearlo, ma è necessaria una conferma esplicita.')
            create_database(values)
        else:
            test_connection(values)
    if CONFIG.exists():
        raise ValueError('Configurazione già presente: procedura iniziale non consentita.')
    # The SQLAlchemy/Alembic modules create their engines at import time, so save config first.
    save_settings(values, initial=True)
    try:
        from schema import upgrade, check_current
        from database import engine, init_database, User, log
        from security import set_password
        upgrade()
        check_current()
        init_database()
        with Session(engine) as session:
            if session.scalar(select(User.id).limit(1)) is not None:
                raise RuntimeError('Utenti già presenti: inizializzazione interrotta.')
            user = User(username=username.strip(), role='admin', active=True)
            set_password(user, password)
            session.add(user)
            log(session, username.strip(), 'bootstrap_admin', username.strip())
            session.commit()
        return {'revision': EXPECTED_REVISION, 'users': 1}
    except Exception:
        # Do not hide a partial initialization; remove only config so setup can resume deliberately.
        CONFIG.unlink(missing_ok=True)
        raise


def setup(values, mode, username, password, audit_key_path=None, *, allow_create_postgres=False):
    if CONFIG.exists():
        raise ValueError('SIPA è già configurato; utilizzare le impostazioni in Amministrazione.')
    if mode == 'existing':
        try:
            result = inspect_existing(values, username, password, audit_key_path)
        except ValueError as exc:
            from pending_upgrade import incompatible
            explanation = incompatible(values, exc)
            if explanation:
                raise ValueError(explanation) from exc
            raise
        key_source = result.pop('audit_key_source', None)
        target = Path(__file__).resolve().parent / '.sipa_audit_key'
        if key_source and Path(key_source).resolve() != target.resolve():
            if target.exists():
                raise ValueError('Esiste già una chiave audit locale diversa: non sovrascriverla.')
            # Staging of the already verified key, no remote database mutation.
            with target.open('xb') as f:
                f.write(Path(key_source).read_bytes())
            os.chmod(target, 0o600)
        save_settings(values, initial=True)
        return result
    if mode == 'new':
        return create_new(values, username, password, allow_create_postgres=allow_create_postgres)
    raise ValueError('Modalità non valida.')


def cli_setup():
    if CONFIG.exists():
        raise SystemExit('Configurazione già presente: --init-admin è riservato alla prima installazione.')
    print('SIPA 0.76.4 — configurazione iniziale senza interfaccia grafica')
    mode = input('Operazione: [1] Crea nuovo / [2] Collega esistente: ').strip()
    if mode not in ('1', '2'):
        raise SystemExit('Operazione non valida')
    username = input('Nome amministratore: ').strip()
    password = getpass.getpass('Password amministratore: ')
    if mode == '1' and password != getpass.getpass('Conferma password: '):
        raise SystemExit('Le password non coincidono')
    driver = (input('Motore [sqlite/postgresql] (sqlite): ').strip().lower() or 'sqlite')
    if driver not in ('sqlite', 'postgresql'):
        raise SystemExit('Motore non valido')
    values = dict(DEFAULT, driver=driver)
    if driver == 'sqlite':
        print('ATTENZIONE:', WARNING)
        values['sqlite_path'] = input(f"Percorso DB SQLite [{values['sqlite_path']}]: ").strip() or values['sqlite_path']
    else:
        for key, label in [('host','Host'),('port','Porta'),('database','Database'),('username','Utente PostgreSQL'),
                           ('sslmode','TLS (disable/allow/prefer/require/verify-ca/verify-full)')]:
            value = input(f'{label} [{values[key]}]: ').strip()
            if value:
                values[key] = value
        values['_password'] = getpass.getpass('Password PostgreSQL (salvata nel portafoglio): ')
    audit_file = input('Percorso chiave audit esistente (.sipa_audit_key), se necessaria [invio=cartella SIPA]: ').strip() if mode == '2' else None
    allow_create = False
    if mode == '1' and driver == 'postgresql':
        from pg_provision import check_database
        status = check_database(values)
        if not status['exists']:
            if not status['can_create']:
                raise SystemExit('Database assente e privilegi CREATEDB insufficienti: contattare l’amministratore PostgreSQL.')
            print(f"Il database {values['database']} NON esiste; SIPA può crearlo sul server {values['host']}.")
            allow_create = input('Digitare CREA DATABASE per confermare: ').strip() == 'CREA DATABASE'
            if not allow_create:
                raise SystemExit('Creazione annullata.')
    result = setup(values, 'new' if mode == '1' else 'existing', username, password, audit_file,
                   allow_create_postgres=allow_create)
    print('Configurazione completata:', result)


def launch_gui():
    import flet as ft

    def wizard(page: ft.Page):
        page.title = 'SIPA 0.76.4 — prima configurazione'
        page.window.width = 850
        page.window.height = 760
        page.scroll = ft.ScrollMode.AUTO
        username = ft.TextField(label='Amministratore SIPA', width=420)
        password = ft.TextField(label='Password amministratore', password=True, can_reveal_password=True, width=420)
        confirm = ft.TextField(label='Conferma password (solo nuovo database)', helper_text='Minimo 8 caratteri, una lettera e un numero', password=True, can_reveal_password=True, width=420)
        mode = ft.RadioGroup(value='new', content=ft.Column([
            ft.Radio(value='new', label='Crea nuovo database'),
            ft.Radio(value='existing', label='Collega database esistente (sola lettura)'),
        ]))
        driver = ft.Dropdown(label='Database', width=280, value='sqlite', options=[
            ft.dropdown.Option('sqlite', 'SQLite'),
            ft.dropdown.Option('postgresql', 'PostgreSQL'),
        ])
        path = ft.TextField(label='File SQLite', value=DEFAULT['sqlite_path'], width=650)
        host = ft.TextField(label='Host', value=DEFAULT['host'], width=240)
        port = ft.TextField(label='Porta', value=str(DEFAULT['port']), width=110)
        dbname = ft.TextField(label='Nome database', value=DEFAULT['database'], width=220)
        dbuser = ft.TextField(label='Utente PostgreSQL', value=DEFAULT['username'], width=220)
        pgpassword = ft.TextField(label='Password PostgreSQL (Keyring)', password=True, can_reveal_password=True, width=380)
        ssl = ft.Dropdown(label='TLS / SSL', value='require', options=[ft.dropdown.Option(x) for x in ('disable', 'allow', 'prefer', 'require', 'verify-ca', 'verify-full')], width=210)
        ssl_warning = ft.Text('ATTENZIONE: disable disattiva la cifratura del collegamento; allow/prefer possono usare connessioni non cifrate. Usare soltanto su una rete isolata e autorizzata.', color=ft.Colors.ORANGE_800, size=12)
        warning = ft.Text(WARNING, color=ft.Colors.ORANGE_800, size=12)
        postgres_info = ft.Text('La password verrà salvata nel portafoglio di sistema dopo la verifica della connessione.', size=12)
        pgcontrols = ft.Column([ft.Row([host, port, dbname], wrap=True),
                                ft.Row([dbuser, pgpassword, ssl], wrap=True), ssl_warning, postgres_info])
        audit_path = ft.TextField(label='Chiave audit originale (.sipa_audit_key): percorso facoltativo', width=650)
        msg = ft.Text(color=ft.Colors.RED_700, selectable=True)
        def change(e=None):
            sqlite = driver.value == 'sqlite'
            path.visible, warning.visible, pgcontrols.visible = sqlite, sqlite, not sqlite
            confirm.visible = mode.value == 'new'
            audit_path.visible = mode.value == 'existing'
            page.update()
        pending_creation = {'identity': None}

        def proceed(e):
            msg.value = 'Verifica in corso...'
            page.update()
            try:
                if mode.value == 'new' and password.value != confirm.value:
                    raise ValueError('Le password non coincidono.')
                values = dict(DEFAULT, driver=driver.value, sqlite_path=path.value,
                              host=host.value, port=port.value, database=dbname.value,
                              username=dbuser.value, sslmode=ssl.value)
                if values['driver'] == 'postgresql':
                    values['_password'] = pgpassword.value
                identity = (values['driver'], values['host'], str(values['port']), values['database'], values['username'], values['sslmode'])
                allow_create = False
                if mode.value == 'new' and driver.value == 'postgresql':
                    from pg_provision import check_database
                    status = check_database(values)
                    if not status['exists']:
                        if not status['can_create']:
                            raise PermissionError('Il database non esiste e l’utente non dispone di CREATEDB. Contattare l’amministratore PostgreSQL.')
                        if pending_creation['identity'] != identity:
                            pending_creation['identity'] = identity
                            msg.color = ft.Colors.ORANGE_800
                            msg.value = (f"ATTENZIONE: il database '{values['database']}' non esiste sul server '{values['host']}'. "
                                         'L’utente dispone di CREATEDB. Premere nuovamente il pulsante per AUTORIZZARE la creazione, '
                                         'seguita dall’inizializzazione dello schema.')
                            page.update()
                            return
                        allow_create = True
                    else:
                        pending_creation['identity'] = None
                result = setup(values, mode.value, username.value or '', password.value or '',
                               audit_path.value or None, allow_create_postgres=allow_create)
                msg.color = ft.Colors.GREEN_700
                msg.value = f'Configurazione completata. Revisione: {result["revision"]}; utenti: {result["users"]}. Chiudere questa finestra e riavviare SIPA.'
                submit.disabled = True
            except Exception as exc:
                msg.color = ft.Colors.RED_700
                msg.value = str(exc)
            page.update()
        mode.on_change = change
        driver.on_select = change
        driver.on_change = change
        submit = ft.Button('Verifica e completa configurazione', on_click=proceed)
        page.add(ft.Container(padding=25, content=ft.Column([
            ft.Text('SIPA 0.76.4 · Prima configurazione', size=25, weight=ft.FontWeight.BOLD),
            ft.Text('Credenziali amministrative: per un nuovo archivio verrà creato questo utente; '
                    'per un archivio esistente ne verrà verificata la password senza modificarlo.'),
            username, password, confirm, ft.Divider(), ft.Text('Operazione', weight=ft.FontWeight.BOLD), mode,
            ft.Text('Motore database', weight=ft.FontWeight.BOLD), driver, warning, path,
            pgcontrols, audit_path, ft.Divider(), submit, msg,
        ], scroll=ft.ScrollMode.AUTO, spacing=12)))
        change()
    ft.run(wizard)
