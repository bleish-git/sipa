from datetime import date
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session
from database import engine, log, MercatinoSpondista, MercatinoSpondistaPresenza, MercatinoSpondistaVersamento, MercatinoGiornata
from security import has_permission
from spondisti_dati import TIPI, valida, vuoto
MODELLI=dict(zip(TIPI,(MercatinoSpondista,MercatinoSpondistaPresenza,MercatinoSpondistaVersamento)))
def check(uid,perm):
    if not has_permission(uid,perm): raise PermissionError('Permesso mancante: '+perm)
def record(row):
    return {c.name:(v.isoformat() if isinstance(v,date) else str(v) if isinstance(v,Decimal) else v) for c in row.__table__.columns for v in [getattr(row,c.name)]}
def archivio(uid):
    check(uid,'mercatino.read')
    with Session(engine) as s: return {k:[record(r) for r in s.scalars(select(m))] for k,m in MODELLI.items()}
def applica(s,uid,username,delta):
    delta=valida(delta)
    if any(delta.values()): check(uid,'mercatino.absence')
    for k in TIPI:
        for r in delta[k]:
            m=MODELLI[k]; old=s.get(m,r['id'])
            if old and record(old)==r: continue
            if k=='anagrafiche': check(uid,'mercatino.update' if old else 'mercatino.create')
            if k=='presenze':
                g=s.get(MercatinoGiornata,r['giornata_id'])
                if not g or date.fromisoformat(r['data']).weekday()!=g.giorno_settimana: raise ValueError('Data/giornata spondista non coerenti.')
                if not s.get(MercatinoSpondista,r['spondista_id']): raise ValueError('Spondista non trovato.')
                if old and any(record(old)[f]!=r[f] for f in ('spondista_id','giornata_id','data')): raise ValueError('Identità della presenza non modificabile.')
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
