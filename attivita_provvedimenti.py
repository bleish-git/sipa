"""Storico pratiche e allegati delle attività economiche."""
from datetime import date
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session
from database import engine, AttivitaEconomica, AttivitaProvvedimento, AttivitaAllegato, log
from security import has_permission
from attivita import _parse_date, _display_date

TIPI = ('Sospensione','Autorizzazione','Ampliamento','Modifica','SCIA','Richiesta','Subingresso','Revoca','Altro')
STATI = ('Attivo','Non attivo','Non applicabile')
MAX_ALLEGATO = 20 * 1024 * 1024

def _perm(uid, write=False):
    if not has_permission(uid, 'attivita.update' if write else 'attivita.read'):
        raise PermissionError('Operazione non autorizzata.')

def _prov(session, aid, pid):
    item = session.get(AttivitaProvvedimento, pid)
    if item is None or item.attivita_id != aid:
        raise ValueError('Provvedimento non trovato nel fascicolo.')
    return item

def elenco(uid, aid):
    _perm(uid)
    with Session(engine) as session:
        items = session.scalars(select(AttivitaProvvedimento).where(
            AttivitaProvvedimento.attivita_id==aid).order_by(
            AttivitaProvvedimento.data.desc(), AttivitaProvvedimento.id.desc())).all()
        return [dict(id=p.id, data=_display_date(p.data), tipologia=p.tipologia, numero=p.numero,
            protocollo=p.protocollo, descrizione=p.descrizione, stato=p.stato, note=p.note,
            data_sospensione_inizio=_display_date(p.data_sospensione_inizio),
            data_sospensione_fine=_display_date(p.data_sospensione_fine)) for p in items]

def salva(uid, actor, aid, values, pid=None):
    _perm(uid, True)
    d = _parse_date(values,'data')
    if not d: raise ValueError('Data del provvedimento obbligatoria.')
    tipo=values.get('tipologia')
    stato=values.get('stato')
    if tipo not in TIPI or stato not in STATI: raise ValueError('Tipologia o stato non valido.')
    start=_parse_date(values,'data_sospensione_inizio')
    end=_parse_date(values,'data_sospensione_fine')
    if tipo=='Sospensione':
        if not start: raise ValueError('Indicare inizio sospensione.')
        if end and end<start: raise ValueError('Fine sospensione precedente all’inizio.')
    elif start or end: raise ValueError('Le date di sospensione sono ammesse solo per una sospensione.')
    fields=dict(data=d, tipologia=tipo, stato=stato, data_sospensione_inizio=start, data_sospensione_fine=end)
    for k in ('numero','protocollo','descrizione','note'):
        fields[k]=(values.get(k) or '').strip()
    if len(fields['numero'])>120 or len(fields['protocollo'])>120: raise ValueError('Numero e protocollo: massimo 120 caratteri.')
    with Session(engine) as session:
        if session.get(AttivitaEconomica,aid) is None: raise ValueError('Attività non trovata.')
        if pid is None:
            p=AttivitaProvvedimento(attivita_id=aid,**fields)
            session.add(p)
        else:
            p=_prov(session,aid,pid)
            for k,v in fields.items(): setattr(p,k,v)
        session.flush()
        out=p.id
        log(session,actor,'attivita.provvedimento.'+('create' if pid is None else 'update'),str(out),f'Fascicolo ID {aid}: {tipo}')
        session.commit()
        return out

def allegati(uid, aid, pid):
    _perm(uid)
    with Session(engine) as session:
        _prov(session,aid,pid)
        rows=session.execute(select(AttivitaAllegato.id,AttivitaAllegato.nome,AttivitaAllegato.dimensione)
            .where(AttivitaAllegato.provvedimento_id==pid).order_by(AttivitaAllegato.id)).all()
        return [dict(id=r.id,nome=r.nome,dimensione=r.dimensione) for r in rows]

def carica(uid, actor, aid, pid, nome, raw):
    _perm(uid, True)
    nome=Path(nome.replace('\\','/')).name
    if not nome or nome in ('.','..') or len(nome)>255: raise ValueError('Nome file non valido.')
    if not raw or len(raw)>MAX_ALLEGATO: raise ValueError('File vuoto o superiore a 20 MiB.')
    with Session(engine) as session:
        _prov(session,aid,pid)
        a=AttivitaAllegato(provvedimento_id=pid,nome=nome,contenuto=raw,dimensione=len(raw))
        session.add(a); session.flush()
        log(session,actor,'attivita.allegato.create',str(a.id),f'Provvedimento {pid}: {nome}')
        session.commit()

def scarica(uid, aid, pid, fid):
    _perm(uid)
    with Session(engine) as session:
        _prov(session,aid,pid)
        a=session.get(AttivitaAllegato,fid)
        if a is None or a.provvedimento_id!=pid: raise ValueError('Allegato non trovato.')
        return a.nome,a.contenuto
