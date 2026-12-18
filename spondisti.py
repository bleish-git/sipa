from datetime import date
from decimal import Decimal
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from database import engine, log, MercatinoSpondista, MercatinoSpondistaPresenza, MercatinoSpondistaVersamento, MercatinoGiornata
from security import has_permission
from spondisti_dati import TIPI, valida, vuoto, valida_delta
MODELLI=dict(zip(TIPI,(MercatinoSpondista,MercatinoSpondistaPresenza,MercatinoSpondistaVersamento)))
def check(uid,perm):
    if not has_permission(uid,perm): raise PermissionError('Permesso mancante: '+perm)
def record(row):
    return {c.name:(v.isoformat() if isinstance(v,date) else str(v) if isinstance(v,Decimal) else v) for c in row.__table__.columns for v in [getattr(row,c.name)]}
def archivio(uid):
    check(uid,'mercatino.read')
    with Session(engine) as s: return {k:[record(r) for r in s.scalars(select(m))] for k,m in MODELLI.items()}
def applica(s,uid,username,delta):
    delta=valida_delta(delta)
    if any(delta[k] for k in TIPI) or any(delta['eliminazioni'].values()): check(uid,'mercatino.absence')
    for k in ('versamenti','presenze'):
        for rid in delta['eliminazioni'][k]:
            old=s.get(MODELLI[k],rid)
            if old is None: continue
            if k=='presenze' and s.scalar(select(MercatinoSpondistaVersamento.id).where(MercatinoSpondistaVersamento.presenza_id==rid).limit(1)):
                raise ValueError('Eliminazione vietata: presenza con versamenti.')
            s.delete(old);s.flush();log(s,username,'mercatino.spondisti.'+k+'.elimina',rid)
    for k in TIPI:
        for r in delta[k]:
            m=MODELLI[k]; old=s.get(m,r['id'])
            if old and __import__('spondisti_dati').normalizza(k,record(old))==r: continue
            if k=='anagrafiche': check(uid,'mercatino.update' if old else 'mercatino.create')
            if k=='presenze':
                g=s.get(MercatinoGiornata,r['giornata_id'])
                if not g or date.fromisoformat(r['data']).weekday()!=g.giorno_settimana: raise ValueError('Data/giornata spuntista non coerenti.')
                if not s.get(MercatinoSpondista,r['spondista_id']): raise ValueError('Spuntista non trovato.')
                if old and old.spondista_id!=r['spondista_id']: raise ValueError('Spuntista non modificabile.')
                if old and record(old)!=r and s.scalar(select(MercatinoSpondistaVersamento.id).where(MercatinoSpondistaVersamento.presenza_id==old.id).limit(1)):
                    raise ValueError('Modifica vietata: presenza con versamenti.')
            if k=='versamenti':
                if not s.get(MercatinoSpondistaPresenza,r['presenza_id']): raise ValueError('Presenza non trovata.')
                if old and old.presenza_id!=r['presenza_id']: raise ValueError('Presenza del versamento non modificabile.')
            values={f:date.fromisoformat(v) if v and (f=='data' or f.startswith('data_')) else Decimal(v) if v is not None and f in ('importo','importo_dovuto','superficie') else v for f,v in r.items()}
            if old:
                for f,v in values.items(): setattr(old,f,v)
            else: s.add(m(**values))
            s.flush(); log(s,username,'mercatino.spondisti.'+k+'.salva',r['id'])
def salva(uid,username,delta):
    with Session(engine) as s: applica(s,uid,username,delta);s.commit()


def elimina(uid, username, spondista_id):
    """Elimina esclusivamente un'anagrafica priva di storico."""
    check(uid, 'mercatino.update')
    with Session(engine) as s:
        row = s.get(MercatinoSpondista, spondista_id)
        if row is None:
            raise ValueError('Spuntista inesistente.')
        nome = f'{row.cognome} {row.nome}'
        # Il controllo è parte della DELETE, non soltanto della maschera.
        presenze = select(MercatinoSpondistaPresenza.id).where(
            MercatinoSpondistaPresenza.spondista_id == spondista_id)
        result = s.execute(delete(MercatinoSpondista).where(
            MercatinoSpondista.id == spondista_id, ~presenze.exists()))
        if result.rowcount != 1:
            raise ValueError('Eliminazione non consentita: esistono presenze associate.')
        # I versamenti dipendono obbligatoriamente da una presenza.
        log(s, username, 'mercatino.spondisti.anagrafica.elimina', spondista_id, nome)
        s.commit()
