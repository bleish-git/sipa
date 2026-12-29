"""Persistence layer: SQLAlchemy, SQLite for development, PostgreSQL-ready."""
import os
from datetime import date, datetime, timezone
from pathlib import Path
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, String, Text, create_engine, select, event, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

BASE_DIR = Path(__file__).resolve().parent
from db_settings import database_url
DATABASE_URL = database_url()
engine = create_engine(DATABASE_URL, pool_pre_ping=True)

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    salt: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    password_hash: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    role: Mapped[str] = mapped_column(String(30), default='operatore', nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class AttivitaEconomica(Base):
    __tablename__ = 'attivita_economiche'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    titolare: Mapped[str] = mapped_column(String(200), default='', nullable=False)
    pec: Mapped[str] = mapped_column(String(254), default='', nullable=False)
    descrizione: Mapped[str] = mapped_column(Text, default='', nullable=False)
    note: Mapped[str] = mapped_column(Text, default='', nullable=False)
    data_inizio: Mapped[date | None] = mapped_column(Date, nullable=True)
    data_cessazione: Mapped[date | None] = mapped_column(Date, nullable=True)
    data_sospensione_inizio: Mapped[date | None] = mapped_column(Date, nullable=True)
    data_sospensione_fine: Mapped[date | None] = mapped_column(Date, nullable=True)
    tipologia: Mapped[str] = mapped_column(String(80), nullable=False, default='Non specificata')
    numero_fascicolo: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    partita_iva_cf: Mapped[str] = mapped_column(String(32), nullable=False, default='', index=True)
    indirizzo: Mapped[str] = mapped_column(String(300), nullable=False, default='')
    protocollo_inizio: Mapped[str] = mapped_column(String(120), nullable=False, default='')
    riscontro_inizio: Mapped[str] = mapped_column(Text, nullable=False, default='')
    protocollo_cessazione: Mapped[str] = mapped_column(String(120), nullable=False, default='')
    riscontro_cessazione: Mapped[str] = mapped_column(Text, nullable=False, default='')
    note_provvedimenti: Mapped[str] = mapped_column(Text, nullable=False, default='')
    altri_dati: Mapped[str] = mapped_column(Text, nullable=False, default='')

class AttivitaProgressivo(Base):
    __tablename__ = 'attivita_progressivi'
    anno: Mapped[int] = mapped_column(Integer, primary_key=True)
    ultimo: Mapped[int] = mapped_column(Integer, nullable=False)

class AttivitaTipoProvvedimento(Base):
    __tablename__ = 'attivita_tipi_provvedimento'
    nome: Mapped[str] = mapped_column(String(80), primary_key=True)
    chiave: Mapped[str] = mapped_column(String(240), unique=True, nullable=False)
    sospensione: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

class AttivitaProvvedimento(Base):
    __tablename__ = 'attivita_provvedimenti'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attivita_id: Mapped[int] = mapped_column(ForeignKey('attivita_economiche.id'), index=True)
    data: Mapped[date] = mapped_column(Date)
    tipologia: Mapped[str] = mapped_column(String(80), ForeignKey('attivita_tipi_provvedimento.nome', name='fk_provvedimenti_tipo', onupdate='CASCADE'), index=True)
    numero: Mapped[str] = mapped_column(String(120), default='')
    protocollo: Mapped[str] = mapped_column(String(120), default='')
    descrizione: Mapped[str] = mapped_column(Text, default='')
    stato: Mapped[str] = mapped_column(String(20), default='Non applicabile')
    note: Mapped[str] = mapped_column(Text, default='')
    data_sospensione_inizio: Mapped[date | None] = mapped_column(Date)
    data_sospensione_fine: Mapped[date | None] = mapped_column(Date)

class AttivitaAllegato(Base):
    __tablename__ = 'attivita_allegati'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provvedimento_id: Mapped[int] = mapped_column(ForeignKey('attivita_provvedimenti.id'), index=True)
    nome: Mapped[str] = mapped_column(String(255))
    contenuto: Mapped[bytes] = mapped_column(LargeBinary)
    dimensione: Mapped[int] = mapped_column(Integer)

class AttivitaTipologia(Base):
    __tablename__ = 'attivita_tipologie'
    nome: Mapped[str] = mapped_column(String(80), primary_key=True)
    descrizione: Mapped[str] = mapped_column(Text, nullable=False, default='')

class MercatinoDitta(Base):
    __tablename__ = 'mercatino_ditte'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    denominazione: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    stato: Mapped[str] = mapped_column(String(15), nullable=False, default='Attivo')
    note: Mapped[str] = mapped_column(Text, nullable=False, default='')

class MercatinoLuogo(Base):
    __tablename__ = 'mercatino_luoghi'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    descrizione: Mapped[str] = mapped_column(Text, nullable=False, default='')

class MercatinoGiornata(Base):
    __tablename__ = 'mercatino_giornate'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    luogo_id: Mapped[int] = mapped_column(Integer, ForeignKey('mercatino_luoghi.id'), nullable=False, index=True)
    giorno_settimana: Mapped[int] = mapped_column(Integer, nullable=False)
    __table_args__ = (UniqueConstraint('luogo_id','giorno_settimana',name='uq_mercatino_giornata'),)

class MercatinoAssegnazione(Base):
    __tablename__ = 'mercatino_assegnazioni'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ditta_id: Mapped[int] = mapped_column(Integer, ForeignKey('mercatino_ditte.id'), nullable=False, index=True)
    giornata_id: Mapped[int] = mapped_column(Integer, ForeignKey('mercatino_giornate.id'), nullable=False, index=True)
    posto: Mapped[str] = mapped_column(String(30), nullable=False)
    ordine: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valida_dal: Mapped[date | None] = mapped_column(Date, nullable=True)
    valida_al: Mapped[date | None] = mapped_column(Date, nullable=True)

class MercatinoProvvedimento(Base):
    __tablename__ = 'mercatino_provvedimenti'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    numero_atto: Mapped[str] = mapped_column(String(100), nullable=False)
    data_atto: Mapped[date] = mapped_column(Date, nullable=False)
    efficace_dal: Mapped[date] = mapped_column(Date, nullable=False)
    efficace_al: Mapped[date | None] = mapped_column(Date, nullable=True)
    motivazione: Mapped[str] = mapped_column(Text, nullable=False, default='')

class MercatinoProvvedimentoAssegnazione(Base):
    __tablename__ = 'mercatino_provvedimenti_assegnazioni'
    provvedimento_id: Mapped[int] = mapped_column(Integer, ForeignKey('mercatino_provvedimenti.id'), primary_key=True)
    assegnazione_id: Mapped[int] = mapped_column(Integer, ForeignKey('mercatino_assegnazioni.id'), primary_key=True)

class MercatinoRilevazione(Base):
    __tablename__ = 'mercatino_rilevazioni'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    giorno: Mapped[date] = mapped_column(Date, nullable=False)
    giornata_id: Mapped[int] = mapped_column(Integer, ForeignKey('mercatino_giornate.id'), nullable=False)
    stato: Mapped[str] = mapped_column(String(15), nullable=False, default='Bozza')
    operatore: Mapped[str] = mapped_column(String(80), nullable=False)
    confermata_il: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, default='')
    __table_args__ = (UniqueConstraint('giorno','giornata_id',name='uq_mercatino_rilevazione'),)

class MercatinoEsito(Base):
    __tablename__ = 'mercatino_esiti'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rilevazione_id: Mapped[int] = mapped_column(Integer, ForeignKey('mercatino_rilevazioni.id'), nullable=False, index=True)
    assegnazione_id: Mapped[int] = mapped_column(Integer, ForeignKey('mercatino_assegnazioni.id'), nullable=False)
    ditta_id: Mapped[int] = mapped_column(Integer, ForeignKey('mercatino_ditte.id'), nullable=False)
    denominazione: Mapped[str] = mapped_column(String(200), nullable=False)
    posto: Mapped[str] = mapped_column(String(30), nullable=False)
    esito: Mapped[str] = mapped_column(String(30), nullable=False)
    __table_args__ = (UniqueConstraint('rilevazione_id','assegnazione_id',name='uq_mercatino_esito'),)

class AuditEvent(Base):
    __tablename__ = 'audit_events'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    actor: Mapped[str] = mapped_column(String(80), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target: Mapped[str] = mapped_column(String(80), default='', nullable=False)
    details: Mapped[str] = mapped_column(String(300), default='', nullable=False)
    previous_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    entry_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)

class Permission(Base):
    __tablename__ = 'permissions'
    code: Mapped[str] = mapped_column(String(90), primary_key=True)
    description: Mapped[str] = mapped_column(String(180), nullable=False)

class RolePermission(Base):
    __tablename__ = 'role_permissions'
    role: Mapped[str] = mapped_column(String(30), primary_key=True)
    permission_code: Mapped[str] = mapped_column(String(90), ForeignKey('permissions.code'), primary_key=True)

class LoginThrottle(Base):
    __tablename__ = 'login_throttle'
    identifier: Mapped[str] = mapped_column(String(130), primary_key=True)
    failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

PERMISSIONS = {
    'dashboard.view':'Consultare dashboard',
    'mercatino.read':'Consultare mercatino', 'mercatino.create':'Inserire ditte mercatino',
    'mercatino.update':'Modificare ditte mercatino', 'mercatino.absence':'Registrare assenze mercatino',
    'mercatino.export':'Stampare mercatino',
    'attivita.read':'Consultare attività', 'attivita.create':'Inserire attività',
    'attivita.update':'Modificare attività', 'attivita.void':'Annullare attività',
    'verbali.read':'Consultare verbali', 'verbali.create':'Inserire verbali',
    'verbali.update':'Modificare verbali', 'verbali.void':'Annullare verbali',
    'accertamenti.read':'Consultare accertamenti', 'accertamenti.create':'Inserire accertamenti',
    'documenti.read':'Consultare documenti', 'documenti.export':'Esportare documenti',
    'users.manage':'Gestire utenti', 'permissions.manage':'Gestire permessi',
    'audit.read':'Consultare audit', 'backup.manage':'Gestire backup',
}
DEFAULT_ROLES = {
    'admin': set(PERMISSIONS),
    'responsabile': set(PERMISSIONS)-{'users.manage','permissions.manage','backup.manage'},
    'operatore': {'mercatino.read','mercatino.create','mercatino.update','mercatino.absence','mercatino.export','dashboard.view','attivita.read','attivita.create','attivita.update',
                 'verbali.read','verbali.create','verbali.update',
                 'accertamenti.read','accertamenti.create','documenti.read'},
    'consultazione': {'mercatino.read','mercatino.export','dashboard.view','attivita.read','verbali.read','accertamenti.read','documenti.read'},
}

def init_database():
    from schema import check_current
    check_current()
    with Session(engine) as session:
        for code, description in PERMISSIONS.items():
            if session.get(Permission, code) is None:
                session.add(Permission(code=code, description=description))
        for role, codes in DEFAULT_ROLES.items():
            for code in codes:
                if session.get(RolePermission, (role,code)) is None:
                    session.add(RolePermission(role=role, permission_code=code))
        session.commit()


def log(session: Session, actor: str, action: str, target: str = '', details: str = ''):
    # Hash chain: detects accidental or unauthorized changes unless attacker also controls the key.
    import hashlib, hmac, json
    from datetime import timezone
    from pathlib import Path
    key_path = BASE_DIR / '.sipa_audit_key'
    if not key_path.exists():
        import secrets
        try:
            with key_path.open('xb') as f:
                f.write(secrets.token_bytes(32))
            os.chmod(key_path, 0o600)
        except FileExistsError:
            pass
    key = key_path.read_bytes()
    session.flush()
    previous = session.scalar(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(1))
    previous_hash = previous.entry_hash if previous else 'GENESIS'
    created = datetime.now(timezone.utc)
    entry = AuditEvent(created_at=created, actor=actor, action=action, target=target,
                       details=details[:300], previous_hash=previous_hash)
    payload = json.dumps([created.isoformat(), actor, action, target, details[:300], previous_hash], ensure_ascii=False)
    entry.entry_hash = hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()
    session.add(entry)

# Registro occupazioni occasionali: ID UUID generati anche offline.
from decimal import Decimal
from sqlalchemy import Numeric, CheckConstraint

class MercatinoSpondista(Base):
    __tablename__='mercatino_spondisti'
    id: Mapped[str]=mapped_column(String(36),primary_key=True)
    nome: Mapped[str]=mapped_column(String(100))
    cognome: Mapped[str]=mapped_column(String(100))
    partita_iva: Mapped[str]=mapped_column(String(30))
    codice_fiscale: Mapped[str]=mapped_column(String(30))
    comune: Mapped[str]=mapped_column(String(150))
    indirizzo: Mapped[str]=mapped_column(String(300))
    note: Mapped[str]=mapped_column(Text)

class MercatinoSpondistaPresenza(Base):
    __tablename__='mercatino_spondisti_presenze'
    id: Mapped[str]=mapped_column(String(36),primary_key=True)
    spondista_id: Mapped[str]=mapped_column(ForeignKey('mercatino_spondisti.id'),index=True)
    giornata_id: Mapped[int]=mapped_column(ForeignKey('mercatino_giornate.id'),index=True)
    data: Mapped[date]=mapped_column(Date)
    posizione: Mapped[str]=mapped_column(String(300))
    superficie: Mapped[Decimal|None]=mapped_column(Numeric(10,2))
    importo_dovuto: Mapped[Decimal]=mapped_column(Numeric(10,2))
    data_consegna: Mapped[date|None]=mapped_column(Date)
    note: Mapped[str]=mapped_column(Text)
    __table_args__=(UniqueConstraint('spondista_id','giornata_id','data',name='uq_spondista_presenza'),CheckConstraint('importo_dovuto >= 0'),CheckConstraint('superficie >= 0'))

class MercatinoSpondistaVersamento(Base):
    __tablename__='mercatino_spondisti_versamenti'
    id: Mapped[str]=mapped_column(String(36),primary_key=True)
    presenza_id: Mapped[str]=mapped_column(ForeignKey('mercatino_spondisti_presenze.id'),index=True)
    data_versamento: Mapped[date]=mapped_column(Date)
    data_esibizione: Mapped[date]=mapped_column(Date)
    importo: Mapped[Decimal]=mapped_column(Numeric(10,2))
    estremi: Mapped[str]=mapped_column(String(300))
    note: Mapped[str]=mapped_column(Text)
    __table_args__=(CheckConstraint('importo > 0'),)
