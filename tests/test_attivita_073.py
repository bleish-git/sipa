"""Integration test on a disposable SQLite database, never on a production DB."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class AttivitaTest(unittest.TestCase):
    def run_isolated(self, code):
        with tempfile.TemporaryDirectory() as d:
            config=Path(d)/'db.json'
            config.write_text(json.dumps({'driver':'sqlite','sqlite_path':str(Path(d)/'test.db')}))
            env=dict(os.environ,SIPA_TARGET_CONFIG=str(config),PYTHONPATH=str(ROOT))
            result=subprocess.run([sys.executable,'-c',code],cwd=ROOT,env=env,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_migration_workflow(self):
        self.run_isolated("""
from datetime import date,timedelta
from pathlib import Path
from alembic import command
from sqlalchemy import text
from sqlalchemy.orm import Session
import database
from schema import config, HEAD
# Isolate the audit key too.
database.BASE_DIR = Path(__import__('os').environ['SIPA_TARGET_CONFIG']).parent
command.upgrade(config(),'0009_spondisti')
today=date.today()
with database.engine.begin() as c:
    c.execute(text('INSERT INTO attivita_economiche (nome,numero_fascicolo,data_sospensione_inizio) VALUES (:n,:f,:s)'),
        {'n':'LEGACY','f':f'{today.year}.005','s':today})
    c.execute(text("INSERT INTO attivita_economiche (nome,numero_fascicolo) VALUES ('SENZA NUMERO','')"))
command.upgrade(config(),'head')
assert HEAD=='0010_attivita_provvedimenti'
database.init_database()
with Session(database.engine) as s:
    user=database.User(username='test',role='admin',active=True,salt=b'x',password_hash=b'x')
    s.add(user);s.flush();uid=user.id;s.commit()
import attivita as a, attivita_provvedimenti as p
from stampa_attivita import stampa_pdf
old=a.elenco(uid, 'LEGACY')[0]
assert old['stato']=='Sospesa'
assert len(p.elenco(uid,old['id']))==1
num=a.prossimo_fascicolo(uid)
assert num==f'{today.year}.007',num
v={'nome':'Nuovo negozio','numero_fascicolo':num,'partita_iva_cf':'01234567890','indirizzo':'Via Roma','descrizione':'Vendita & servizi'}
aid=a.salva(uid,'test',v)
assert a.elenco(uid,'01234567890')[0]['id']==aid
try: a.salva(uid,'test',v)
except ValueError: pass
else: raise AssertionError('duplicate accepted')
assert a.prossimo_fascicolo(uid)==f'{today.year}.008'
v.update(numero_fascicolo=f'{today.year}.010')
a.salva(uid,'test',v,aid)
assert a.prossimo_fascicolo(uid)==f'{today.year}.011'
fmt=lambda d:d.strftime('%d/%m/%Y')
params={'data':fmt(today),'tipologia':'Sospensione','stato':'Attivo','data_sospensione_inizio':fmt(today),'data_sospensione_fine':fmt(today)}
pid=p.salva(uid,'test',aid,params)
assert a.dettaglio(uid,aid)['stato']=='Sospesa'
pid2=p.salva(uid,'test',aid,dict(params,data_sospensione_fine=fmt(today+timedelta(days=2))))
p.salva(uid,'test',aid,dict(params,stato='Non attivo'),pid)
assert a.dettaglio(uid,aid)['stato']=='Sospesa'
p.salva(uid,'test',aid,dict(params,stato='Non attivo'),pid2)
assert a.dettaglio(uid,aid)['stato']=='Attiva'
p.carica(uid,'test',aid,pid,'documento.pdf',b'example')
file=p.allegati(uid,aid,pid)[0]
assert p.scarica(uid,aid,pid,file['id'])==('documento.pdf',b'example')
try: p.scarica(uid,old['id'],pid,file['id'])
except ValueError: pass
else: raise AssertionError('cross-fascicle access')
pdf=Path(__import__('os').environ['SIPA_TARGET_CONFIG']).parent/'report.pdf'
stampa_pdf(a.elenco(uid),destinazione=pdf)
assert pdf.read_bytes().startswith(b'%PDF')
""")

    def test_duplicates_preflight(self):
        self.run_isolated("""
from alembic import command
from sqlalchemy import text,inspect
from schema import config
from database import engine
command.upgrade(config(),'0009_spondisti')
with engine.begin() as c:
    c.execute(text("INSERT INTO attivita_economiche (nome,numero_fascicolo) VALUES ('A','X'),('B','X')"))
try: command.upgrade(config(),'head')
except RuntimeError as e: assert 'duplicati' in str(e)
else: raise AssertionError('duplicate migration should stop')
assert not inspect(engine).has_table('attivita_provvedimenti')
assert 'partita_iva_cf' not in [c['name'] for c in inspect(engine).get_columns('attivita_economiche')]
""")

if __name__ == '__main__': unittest.main()
