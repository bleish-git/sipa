"""Archivio SQLite con modifiche ed eliminazioni pendenti fino al riscontro Desktop."""
import json, sqlite3
from contextlib import contextmanager
from archivio_locale import _folder
from spondisti_dati import vuoto, valida, valida_delta, applica_delta, TIPI
@contextmanager
def db():
    c=sqlite3.connect(_folder()/'spondisti.sqlite')
    try:
        c.execute('CREATE TABLE IF NOT EXISTS archivio (id INTEGER PRIMARY KEY, base TEXT NOT NULL, delta TEXT NOT NULL)')
        c.execute('INSERT OR IGNORE INTO archivio VALUES (1,?,?)',(json.dumps(vuoto()),json.dumps(vuoto())))
        yield c
        c.commit()
    finally: c.close()
def leggi(c):
    b,d=(json.loads(x) for x in c.execute('SELECT base,delta FROM archivio WHERE id=1').fetchone())
    return b,valida_delta(d)
def scrivi(c,b,d): c.execute('UPDATE archivio SET base=?,delta=? WHERE id=1',(json.dumps(b),json.dumps(d)))
def importa(snapshot):
    snapshot=valida(snapshot)
    with db() as c:
        _,d=leggi(c)
        for k in TIPI:
            index={r['id']:r for r in snapshot[k]}
            d[k]=[r for r in d[k] if index.get(r['id'])!=r]
            if k in d['eliminazioni']: d['eliminazioni'][k]=[i for i in d['eliminazioni'][k] if i in index]
        scrivi(c,snapshot,d)
def archivio():
    with db() as c: return applica_delta(*leggi(c))
def modifiche():
    with db() as c: return leggi(c)[1]
def salva(delta):
    delta=valida_delta(delta)
    with db() as c:
        b,d=leggi(c);current=applica_delta(b,d)
        for k in ('versamenti','presenze'):
            for i in delta['eliminazioni'][k]:
                if k=='presenze' and any(v['presenza_id']==i for v in current['versamenti']): raise ValueError('Presenza con versamenti.')
                current[k]=[r for r in current[k] if r['id']!=i]
                d[k]=[r for r in d[k] if r['id']!=i]
                # Anche un record creato offline potrebbe essere già stato esportato.
                if i not in d['eliminazioni'][k]: d['eliminazioni'][k].append(i)
        for k in TIPI:
            index={r['id']:r for r in d[k]}
            for r in delta[k]:
                if k=='presenze' and any(v['presenza_id']==r['id'] for v in current['versamenti']): raise ValueError('Presenza con versamenti.')
                if r['id'] in d['eliminazioni'].get(k,[]): raise ValueError('Record eliminato.')
                index[r['id']]=r
            d[k]=list(index.values())
        scrivi(c,b,d)
