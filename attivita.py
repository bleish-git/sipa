"""Gestione attività commerciali; stato calcolato, mai memorizzato."""
from datetime import date, datetime
import re
from unicodedata import normalize
from sqlalchemy import select, or_, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from database import engine, AttivitaEconomica, AttivitaTipologia, AttivitaProgressivo, AttivitaProvvedimento, AttivitaTipoProvvedimento, AttivitaAllegato, log
from security import has_permission
from controlli_fiscali import normalizza_fiscale, verifica_fiscale, similarita

TIPOLOGIE = ('Non specificata', 'Commercio', 'Somministrazione', 'Artigianato', 'Servizi', 'Altro')
STATI = ('Tutte', 'Attiva', 'Da iniziare', 'Sospesa', 'Cessata')


def elenco_tipologie(user_id):
    if not has_permission(user_id, 'attivita.read'):
        raise PermissionError('Non autorizzato alla consultazione delle tipologie.')
    with Session(engine) as session:
        return [{'nome': item.nome, 'descrizione': item.descrizione}
                for item in session.scalars(select(AttivitaTipologia).order_by(AttivitaTipologia.nome)).all()]


def salva_tipologia(user_id, username, nome, descrizione, nome_originale=None):
    if not has_permission(user_id, 'attivita.update'):
        raise PermissionError('Permesso di modifica attività necessario.')
    nome = (nome or '').strip()
    descrizione = (descrizione or '').strip()
    if not nome or len(nome) > 80:
        raise ValueError('Nome tipologia obbligatorio (massimo 80 caratteri).')
    if len(descrizione) > 2000:
        raise ValueError('Descrizione troppo lunga (massimo 2000 caratteri).')
    with Session(engine) as session:
        if nome_originale:
            item = session.get(AttivitaTipologia, nome_originale)
            if item is None:
                raise ValueError('Tipologia non trovata.')
            if nome != nome_originale:
                if session.get(AttivitaTipologia, nome) is not None:
                    raise ValueError('Esiste già una tipologia con questo nome.')
                # Aggiornamento atomico dei riferimenti esistenti (nessun record perso).
                for att in session.scalars(select(AttivitaEconomica).where(AttivitaEconomica.tipologia == nome_originale)):
                    att.tipologia = nome
                session.delete(item)
                session.flush()
                session.add(AttivitaTipologia(nome=nome, descrizione=descrizione))
            else:
                item.descrizione = descrizione
            action = 'attivita.tipologia.update'
        else:
            if session.get(AttivitaTipologia, nome) is not None:
                raise ValueError('Tipologia già esistente.')
            session.add(AttivitaTipologia(nome=nome, descrizione=descrizione))
            action = 'attivita.tipologia.create'
        log(session, username, action, nome, f'Tipologia {nome}'[:300])
        session.commit()


def elimina_tipologia(user_id, username, nome):
    if not has_permission(user_id, 'attivita.update'):
        raise PermissionError('Permesso di modifica attività necessario.')
    if nome == 'Non specificata':
        raise ValueError('La tipologia predefinita non può essere eliminata.')
    with Session(engine) as session:
        item = session.get(AttivitaTipologia, nome)
        if item is None:
            raise ValueError('Tipologia non trovata.')
        # Blocco in presenza di collegamenti: SERIALIZABLE/lock applicativo per
        # multiutente richiederebbe un FK; la migrazione mantiene compatibilità.
        count = session.scalar(select(func.count()).select_from(AttivitaEconomica).where(AttivitaEconomica.tipologia == nome))
        if count:
            raise ValueError(f'Tipologia associata a {count} attività: cancellazione non consentita.')
        session.delete(item)
        log(session, username, 'attivita.tipologia.delete', nome, f'Tipologia {nome}'[:300])
        session.commit()


def _sospensioni(session, oggi):
    return set(session.scalars(select(AttivitaProvvedimento.attivita_id).join(AttivitaTipoProvvedimento,
        AttivitaProvvedimento.tipologia == AttivitaTipoProvvedimento.nome).where(
        AttivitaTipoProvvedimento.sospensione.is_(True),
        AttivitaProvvedimento.stato != 'Non attivo',
        AttivitaProvvedimento.data_sospensione_inizio <= oggi,
        or_(AttivitaProvvedimento.data_sospensione_fine == None,
            AttivitaProvvedimento.data_sospensione_fine >= oggi))).all())


def stato(item, oggi=None, sospese=None):
    oggi = oggi or date.today()
    # La data esplicita prevale sul protocollo: una cessazione futura
    # non modifica lo stato corrente dell'attività.
    if item.data_cessazione is not None:
        if item.data_cessazione <= oggi:
            return 'Cessata'
    elif (item.protocollo_cessazione or '').strip():
        return 'Cessata'
    if item.data_inizio is not None and item.data_inizio > oggi:
        return 'Da iniziare'
    if sospese is None:
        with Session(engine) as session:
            sospese = _sospensioni(session, oggi)
    return 'Sospesa' if item.id in sospese else 'Attiva'


MAX_PROGRESSIVO = 2_147_483_647  # INTEGER del contatore annuale

def anno_fascicolo(numero):
    """Riconosce l'anno nel formato nuovo, storico o riferimento manuale esplicito."""
    numero=(numero or '').strip()
    m=re.fullmatch(r'.+/([0-9]{4})',numero) or re.fullmatch(r'([0-9]{4})\..+',numero)
    return int(m.group(1)) if m else None


def _progressivo_fascicolo(numero):
    """Coppia (anno, progressivo) nei due formati numerici equivalenti."""
    numero=(numero or '').strip()
    m=re.fullmatch(r'([0-9]+)/([0-9]{4})',numero)
    if m:
        n,anno=map(int,m.groups())
    else:
        m=re.fullmatch(r'([0-9]{4})\.([0-9]+)',numero)
        if not m: return None
        anno,n=map(int,m.groups())
    return (anno,n) if 0<=n<=MAX_PROGRESSIVO else None


def anni_fascicoli(user_id):
    if not has_permission(user_id,'attivita.read'):
        raise PermissionError('Non autorizzato alla consultazione delle attività.')
    with Session(engine) as session:
        years={anno_fascicolo(num) for num in session.scalars(select(AttivitaEconomica.numero_fascicolo))}
    return sorted((years-{None}) | {date.today().year},reverse=True)


def prossimo_fascicolo(user_id, anno=None):
    if not has_permission(user_id, 'attivita.create'):
        raise PermissionError('Inserimento non autorizzato.')
    anno = anno or date.today().year
    with Session(engine) as session:
        counter = session.get(AttivitaProgressivo, anno)
        n = counter.ultimo if counter else 0
        for num in session.scalars(select(AttivitaEconomica.numero_fascicolo)):
            parsed=_progressivo_fascicolo(num)
            if parsed and parsed[0]==anno:
                n=max(n,parsed[1])
        if n >= MAX_PROGRESSIVO:
            raise ValueError(f'Progressivo esaurito per {anno}.')
        return f'{n+1}/{anno:04d}'


def _aggiorna_progressivo(session, numero):
    parsed=_progressivo_fascicolo(numero)
    if parsed is None: return
    anno, ultimo = parsed
    if session.bind.dialect.name == 'postgresql':
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    stmt = insert(AttivitaProgressivo).values(anno=anno, ultimo=ultimo)
    # Aggiornamento atomico e lock della riga annuale fino al commit.
    session.execute(stmt.on_conflict_do_update(index_elements=['anno'],
        set_={'ultimo': ultimo}, where=AttivitaProgressivo.ultimo < ultimo))


def _verifica_numero_equivalente(session, numero, item_id):
    parsed=_progressivo_fascicolo(numero)
    if parsed is None: return
    # Serializza inserimenti/modifiche numeriche nell'anno anche quando il numero
    # esiste nel formato equivalente storico (il vincolo UNIQUE è sul testo).
    _aggiorna_progressivo(session,numero)
    for pk,old in session.execute(select(AttivitaEconomica.id,AttivitaEconomica.numero_fascicolo)):
        if pk!=item_id and _progressivo_fascicolo(old)==parsed:
            raise ValueError(f'Numero fascicolo già utilizzato nel formato {old}.')


def _display_date(value):
    return value.strftime('%d/%m/%Y') if value else ''


def _record(item, sospese=None, oggi=None):
    return dict(id=item.id, nome=(item.nome or '').upper(), titolare=item.titolare,
                tipologia=item.tipologia or 'Non specificata', pec=item.pec,
                descrizione=item.descrizione, note=item.note,
                numero_fascicolo=item.numero_fascicolo, indirizzo=item.indirizzo, partita_iva_cf=(item.partita_iva_cf or '').upper(),
                protocollo_inizio=item.protocollo_inizio, riscontro_inizio=item.riscontro_inizio,
                protocollo_cessazione=item.protocollo_cessazione, riscontro_cessazione=item.riscontro_cessazione,
                note_provvedimenti=item.note_provvedimenti, altri_dati=item.altri_dati,
                data_inizio=_display_date(item.data_inizio),
                data_cessazione=_display_date(item.data_cessazione),
                data_sospensione_inizio=_display_date(item.data_sospensione_inizio),
                data_sospensione_fine=_display_date(item.data_sospensione_fine),
                stato=stato(item, oggi, sospese))


def normalizza_anno_fascicolo(anno=None):
    valore = str(anno if anno is not None else '').strip()
    if not valore or valore.casefold() == 'tutti':
        return None
    if not re.fullmatch(r'[0-9]{4}', valore):
        raise ValueError('Anno fascicolo non valido.')
    return int(valore)


def elenco(user_id, ricerca='', filtro='Tutte', anno=None):
    if not has_permission(user_id, 'attivita.read'):
        raise PermissionError('Non autorizzato alla consultazione delle attività.')
    ricerca = (ricerca or '').strip()
    if ricerca and len(ricerca) < 3:
        return []
    if filtro not in STATI:
        raise ValueError('Filtro non valido.')
    anno=normalizza_anno_fascicolo(anno)
    with Session(engine) as session:
        query = select(AttivitaEconomica)
        # Unicode casefold: comportamento identico anche su SQLite, il cui LOWER
        # integrato è limitato ai caratteri ASCII. Mantiene OR e ricerca letterale.
        items = session.scalars(query.order_by(AttivitaEconomica.nome, AttivitaEconomica.id)).all()
        if anno is not None:
            items=[item for item in items if anno_fascicolo(item.numero_fascicolo)==anno]
        if ricerca:
            def fold(value):
                return normalize('NFC', value or '').casefold()
            tokens = [fold(t) for t in ricerca.split()]
            keys = ('nome','titolare','descrizione','note','numero_fascicolo','indirizzo','partita_iva_cf')
            items = [item for item in items if any(
                token in fold(getattr(item,k)) for token in tokens for k in keys)]
        oggi = date.today()
        sospese = _sospensioni(session, oggi)
        return [_record(item, sospese, oggi) for item in items if filtro == 'Tutte' or stato(item, oggi, sospese) == filtro]


def dettaglio(user_id, item_id):
    if not has_permission(user_id, 'attivita.read'):
        raise PermissionError('Accesso non autorizzato.')
    with Session(engine) as session:
        item = session.get(AttivitaEconomica, item_id)
        if item is None:
            raise ValueError('Attività non trovata.')
        oggi = date.today()
        return _record(item, _sospensioni(session, oggi), oggi)


def _parse_date(values, key):
    value = (values.get(key) or '').strip()
    if not value:
        return None
    try:
        return datetime.strptime(value, '%d/%m/%Y').date()
    except ValueError as exc:
        raise ValueError(f'Data non valida per {key}: utilizzare GG/MM/AAAA.') from exc


def _controlla_fiscale(value, precedente=None):
    codice=normalizza_fiscale(value)
    categoria,errore=verifica_fiscale(codice)
    if errore and (precedente is None or codice!=normalizza_fiscale(precedente)):
        raise ValueError(errore)
    return codice,categoria,errore


def controlli_salvataggio(user_id, values, item_id=None):
    permission='attivita.update' if item_id is not None else 'attivita.create'
    if not has_permission(user_id, permission) or not has_permission(user_id,'attivita.read'):
        raise PermissionError('Operazione non autorizzata.')
    with Session(engine) as session:
        corrente=session.get(AttivitaEconomica,item_id) if item_id is not None else None
        if item_id is not None and corrente is None: raise ValueError('Attività non trovata.')
        codice,categoria,errore=_controlla_fiscale(values.get('partita_iva_cf'),corrente.partita_iva_cf if corrente else None)
        matches=[]
        rows=session.execute(select(AttivitaEconomica.id,AttivitaEconomica.numero_fascicolo,
            AttivitaEconomica.nome,AttivitaEconomica.titolare,AttivitaEconomica.partita_iva_cf)).all()
        for row in rows:
            if row.id==item_id: continue
            fiscale=bool(codice and codice==normalizza_fiscale(row.partita_iva_cf))
            n=similarita(values.get('nome'),row.nome,azienda=True)
            t=similarita(values.get('titolare'),row.titolare)
            motivi=[]
            if fiscale: motivi.append('P. IVA / C.F. coincidente')
            if n>=.82: motivi.append('Nome attività simile')
            if t>=.84: motivi.append('Titolare simile')
            if motivi:
                matches.append(dict(id=row.id,fascicolo=row.numero_fascicolo,nome=(row.nome or '').upper(),
                    titolare=row.titolare,motivi=motivi, fiscale=fiscale,punteggio=max(n,t)))
        matches.sort(key=lambda r:(not r['fiscale'],-r['punteggio'],r['fascicolo']))
        return dict(categoria=categoria,avviso_storico=errore,matches=matches)


def salva(user_id, username, values, item_id=None):
    permission = 'attivita.update' if item_id is not None else 'attivita.create'
    if not has_permission(user_id, permission):
        raise PermissionError('Non hai il permesso di salvare questa attività.')
    nome = (values.get('nome') or '').strip().upper()
    if not nome:
        raise ValueError('Il nome dell’attività è obbligatorio.')
    if len(nome) > 200:
        raise ValueError('Il nome supera 200 caratteri.')
    start = _parse_date(values, 'data_inizio')
    end = _parse_date(values, 'data_cessazione')
    if start and end and end < start:
        raise ValueError('La data di cessazione non può precedere quella di inizio.')
    tipo = (values.get('tipologia') or 'Non specificata').strip()
    with Session(engine) as check_session:
        if check_session.get(AttivitaTipologia, tipo) is None:
            raise ValueError('Tipologia non presente nel catalogo.')
    fields = {'nome': nome, 'tipologia': tipo,
              'titolare': (values.get('titolare') or '').strip(),
              'pec': (values.get('pec') or '').strip(),
              'descrizione': (values.get('descrizione') or '').strip(),
              'note': (values.get('note') or '').strip(),
              'data_inizio': start, 'data_cessazione': end,
              'partita_iva_cf': normalizza_fiscale(values.get('partita_iva_cf')),
              **{key: (values.get(key) or '').strip() for key in (
                  'numero_fascicolo', 'indirizzo', 'protocollo_inizio', 'riscontro_inizio',
                  'protocollo_cessazione', 'riscontro_cessazione', 'altri_dati')}}
    limits = {'partita_iva_cf': 32, 'numero_fascicolo': 60, 'indirizzo': 300, 'protocollo_inizio': 120,
              'protocollo_cessazione': 120}
    for key, limit in limits.items():
        if len(fields[key]) > limit:
            raise ValueError(f'{key}: massimo {limit} caratteri.')
    if len(fields['titolare']) > 200 or len(fields['pec']) > 254:
        raise ValueError('Titolare o PEC troppo lunghi.')
    with Session(engine) as session:
        item = session.get(AttivitaEconomica, item_id) if item_id is not None else None
        if item_id is not None and item is None:
            raise ValueError('Attività non trovata.')
        _controlla_fiscale(fields['partita_iva_cf'], item.partita_iva_cf if item is not None else None)
        numero = fields['numero_fascicolo']
        if not numero:
            raise ValueError('Numero fascicolo obbligatorio.')
        try:
            if item is None or numero != item.numero_fascicolo:
                _verifica_numero_equivalente(session, numero, item_id)
            if item is None:
                item = AttivitaEconomica(**fields)
                session.add(item)
                action = 'attivita.create'
            else:
                for key, value in fields.items():
                    setattr(item, key, value)
                action = 'attivita.update'
            session.flush()
            log(session, username, action, str(item.id), f'Attività: {nome}'[:300])
            pk = item.id
            session.commit()
            return pk
        except IntegrityError as exc:
            session.rollback()
            # Il vincolo SQL resta decisivo anche per due inserimenti simultanei.
            if session.scalar(select(AttivitaEconomica.id).where(
                    AttivitaEconomica.numero_fascicolo == numero)) is not None:
                raise ValueError('Numero fascicolo già utilizzato. Aggiornare il progressivo o sceglierne un altro.') from exc
            raise
