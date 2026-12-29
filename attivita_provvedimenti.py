"""Storico pratiche e allegati delle attività economiche."""
from datetime import date
from pathlib import Path
from unicodedata import normalize
from sqlalchemy import select, update, func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from database import engine, AttivitaEconomica, AttivitaProvvedimento, AttivitaTipoProvvedimento, AttivitaAllegato, log
from security import has_permission
from attivita import _parse_date, _display_date

STATI = ('Attivo','Non attivo','Non applicabile')
MAX_ALLEGATO = 20 * 1024 * 1024

def _perm(uid, write=False):
    if not has_permission(uid, 'attivita.update' if write else 'attivita.read'):
        raise PermissionError('Operazione non autorizzata.')

def _inizia_scrittura(session):
    # SQLite non offre SELECT FOR UPDATE; riserva la scrittura prima di leggere.
    if session.bind.dialect.name == 'sqlite':
        session.execute(text('BEGIN IMMEDIATE'))

def _tipo(session, nome):
    return session.scalar(select(AttivitaTipoProvvedimento).where(
        AttivitaTipoProvvedimento.nome == nome).with_for_update())

def elenco_tipologie(uid):
    _perm(uid)
    with Session(engine) as session:
        return [dict(nome=t.nome,sospensione=t.sospensione) for t in session.scalars(
            select(AttivitaTipoProvvedimento).order_by(AttivitaTipoProvvedimento.chiave))]

def salva_tipologia(uid, actor, nome, sospensione=False, originale=None):
    _perm(uid, True)
    nome=normalize('NFC',(nome or '').strip())
    if not nome or len(nome)>80: raise ValueError('Nome obbligatorio (massimo 80 caratteri).')
    chiave=nome.casefold()
    with Session(engine) as session:
        _inizia_scrittura(session)
        item=_tipo(session,originale) if originale else None
        if originale and item is None: raise ValueError('Tipologia non trovata.')
        duplicate=session.scalar(select(AttivitaTipoProvvedimento).where(AttivitaTipoProvvedimento.chiave==chiave))
        if duplicate and duplicate.nome!=originale: raise ValueError('Tipologia già esistente.')
        if item is not None:
            if bool(sospensione)!=item.sospensione and session.scalar(select(func.count()).select_from(
                AttivitaProvvedimento).where(AttivitaProvvedimento.tipologia==originale)):
                raise ValueError('La natura sospensiva non può essere variata per una tipologia in uso.')
            item.nome=nome
            item.chiave=chiave
            item.sospensione=bool(sospensione)
            session.flush()
            # PostgreSQL esegue ON UPDATE CASCADE; su SQLite anche se i FK sono
            # disattivati dalla configurazione storica, propaga nella transazione.
            if nome!=originale:
                session.execute(update(AttivitaProvvedimento).where(
                    AttivitaProvvedimento.tipologia==originale).values(tipologia=nome))
        else:
            session.add(AttivitaTipoProvvedimento(nome=nome,chiave=chiave,sospensione=bool(sospensione)))
        try:
            log(session,actor,'attivita.provvedimento.tipo.'+('update' if originale else 'create'),nome,
                f'{originale or ""} -> {nome}')
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            raise ValueError('Tipologia già esistente o modificata da un’altra postazione.') from exc

def elimina_tipologia(uid, actor, nome):
    _perm(uid, True)
    with Session(engine) as session:
        _inizia_scrittura(session)
        item=_tipo(session,nome)
        if item is None: raise ValueError('Tipologia non trovata.')
        if session.scalar(select(func.count()).select_from(AttivitaProvvedimento).where(
            AttivitaProvvedimento.tipologia==nome)):
            raise ValueError('Tipologia utilizzata da provvedimenti: cancellazione non consentita.')
        session.delete(item)
        log(session,actor,'attivita.provvedimento.tipo.delete',nome,'Eliminazione tipologia')
        session.commit()

def intestazione(record, breve=False):
    prot=record.get('protocollo') or '—'
    separatore = ' - ' if breve else ' '
    return f"{record['data']} - {'prot.' if breve else 'protocollo'} {prot}{separatore}{record['tipologia'].upper()}"

def riepilogo(records):
    return '\n'.join('• '+intestazione(r,True)+' - '+(' '.join(r['descrizione'].split()) or '—') for r in records)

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
    if stato not in STATI: raise ValueError('Stato non valido.')
    start=_parse_date(values,'data_sospensione_inizio')
    end=_parse_date(values,'data_sospensione_fine')
    fields=dict(data=d, tipologia=tipo, stato=stato, data_sospensione_inizio=start, data_sospensione_fine=end)
    for k in ('numero','protocollo','descrizione','note'):
        fields[k]=(values.get(k) or '').strip()
    if len(fields['numero'])>120 or len(fields['protocollo'])>120: raise ValueError('Numero e protocollo: massimo 120 caratteri.')
    with Session(engine) as session:
        _inizia_scrittura(session)
        catalogo=_tipo(session,tipo)
        if catalogo is None: raise ValueError('Tipologia non valida: aggiornare il catalogo.')
        if catalogo.sospensione:
            if not start: raise ValueError('Indicare inizio sospensione.')
            if end and end<start: raise ValueError('Fine sospensione precedente all’inizio.')
        elif start or end: raise ValueError('Le date di sospensione sono ammesse solo per una sospensione.')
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
