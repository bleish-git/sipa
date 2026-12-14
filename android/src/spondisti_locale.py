"""Archivio privato SQLite; conserva modifiche fino al riscontro del Desktop."""
import json, sqlite3
from contextlib import contextmanager
from archivio_locale import _folder
from spondisti_dati import vuoto, valida, unisci, TIPI
@contextmanager
def db():
    c=sqlite3.connect(_folder()/'spondisti.sqlite')
    try:
        c.execute('CREATE TABLE IF NOT EXISTS archivio (id INTEGER PRIMARY KEY, base TEXT NOT NULL, delta TEXT NOT NULL)')
        c.execute('INSERT OR IGNORE INTO archivio VALUES (1,?,?)',(json.dumps(vuoto()),json.dumps(vuoto())))
        yield c
        c.commit()
    finally: c.close()
def leggi(c): return tuple(json.loads(x) for x in c.execute('SELECT base,delta FROM archivio WHERE id=1').fetchone())
def scrivi(c,b,d): c.execute('UPDATE archivio SET base=?,delta=? WHERE id=1',(json.dumps(b),json.dumps(d)))
def importa(snapshot):
    snapshot=valida(snapshot)
    with db() as c:
        _,d=leggi(c)
        for k in TIPI:
            index={r['id']:r for r in snapshot[k]}
            d[k]=[r for r in d[k] if index.get(r['id'])!=r]
        scrivi(c,snapshot,d)
def archivio():
    with db() as c: return unisci(*leggi(c))
def modifiche():
    with db() as c: return leggi(c)[1]
def salva(delta):
    delta=valida(delta)
    with db() as c:
        b,d=leggi(c);scrivi(c,b,unisci(d,delta))
