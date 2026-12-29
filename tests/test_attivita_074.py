"""Regressions for SIPA 0.74, disposable SQLite only."""
import unittest
import test_attivita_073

class CatalogoTest(unittest.TestCase):
    run_isolated = test_attivita_073.AttivitaTest.run_isolated
    def test_catalogo_e_scheda(self):
        self.run_isolated("""
from datetime import date
from pathlib import Path
import os
from alembic import command
from sqlalchemy import text
from sqlalchemy.orm import Session
import database
from schema import config, HEAD
database.BASE_DIR=Path(os.environ['SIPA_TARGET_CONFIG']).parent
command.upgrade(config(),'0010_attivita_provvedimenti')
today=date.today()
from io import BytesIO
from reportlab.pdfgen import canvas
stream=BytesIO()
can=canvas.Canvas(stream)
can.drawString(60,700,'CONTENUTO ALLEGATO ORIGINALE')
can.showPage();can.save()
raw=stream.getvalue()
with database.engine.begin() as c:
    c.execute(text("INSERT INTO attivita_economiche (nome,numero_fascicolo,descrizione,note_provvedimenti) VALUES ('ATTIVITÀ','2026.001','Caffè e tè','Nota storica')"))
    aid=c.execute(text('SELECT id FROM attivita_economiche')).scalar_one()
    c.execute(text("INSERT INTO attivita_provvedimenti (attivita_id,data,tipologia,numero,protocollo,descrizione,stato,note,data_sospensione_inizio) VALUES (:aid,:d,'Sospensione','10','1234/2026','Descrizione pratica','Attivo','Nota atto',:d)"),{'aid':aid,'d':today})
    pid=c.execute(text('SELECT id FROM attivita_provvedimenti')).scalar_one()
    c.execute(text("INSERT INTO attivita_allegati (provvedimento_id,nome,contenuto,dimensione) VALUES (:pid,'atto.pdf',:raw,:n)"),{'pid':pid,'raw':raw,'n':len(raw)})
command.upgrade(config(),'head')
assert HEAD=='0011_tipo_provvedimento'
database.init_database()
with Session(database.engine) as s:
    user=database.User(username='test',role='admin',active=True,salt=b'x',password_hash=b'x')
    s.add(user);s.flush();uid=user.id;s.commit()
import attivita as a, attivita_provvedimenti as p
from stampa_attivita import stampa_scheda
assert a.elenco(uid,'attività')[0]['id']==aid
assert a.elenco(uid,'CAFFÈ')[0]['id']==aid
assert a.dettaglio(uid,aid)['stato']=='Sospesa'
assert len(p.elenco_tipologie(uid))==9
p.salva_tipologia(uid,'test','Sospensione temporanea',True,'Sospensione')
assert a.dettaglio(uid,aid)['stato']=='Sospesa'
r=p.elenco(uid,aid)[0]
assert r['tipologia']=='Sospensione temporanea'
assert 'prot. 1234/2026 - SOSPENSIONE TEMPORANEA - Descrizione pratica' in p.riepilogo([r])
assert p.scarica(uid,aid,pid,p.allegati(uid,aid,pid)[0]['id'])==('atto.pdf',raw)
try: p.elimina_tipologia(uid,'test','Sospensione temporanea')
except ValueError: pass
else: raise AssertionError('used type removed')
try: p.salva_tipologia(uid,'test','Sospensione temporanea',False,'Sospensione temporanea')
except ValueError: pass
else: raise AssertionError('used type changed semantics')
p.salva_tipologia(uid,'test','Istanza')
try: p.salva_tipologia(uid,'test','ISTANZA')
except ValueError: pass
else: raise AssertionError('case-insensitive duplicate')
p.salva_tipologia(uid,'test','ISTANZA',False,'Istanza')
p.elimina_tipologia(uid,'test','ISTANZA')
p.salva_tipologia(uid,'test','Sospensione breve',True)
pid2=p.salva(uid,'test',aid,{'data':today.strftime('%d/%m/%Y'),'tipologia':'Sospensione breve','stato':'Attivo','data_sospensione_inizio':today.strftime('%d/%m/%Y'),'descrizione':'Nuovo provvedimento','protocollo':'4321/2026'})
v=a.dettaglio(uid,aid)
v['note_provvedimenti']='Non deve sovrascrivere'
a.salva(uid,'test',v,aid)
assert a.dettaglio(uid,aid)['note_provvedimenti']=='Nota storica'
out=Path(os.environ['SIPA_TARGET_CONFIG']).parent/'scheda.pdf'
stampa_scheda(uid,aid,out)
assert out.read_bytes().startswith(b'%PDF')
try:
    import fitz
except ImportError: pass
else:
    with fitz.open(out) as f:
        txt=' '.join(page.get_text() for page in f)
    for expected in ['1234/2026','4321/2026','Descrizione pratica','Nuovo provvedimento','Nota storica','atto.pdf','2026.001','CONTENUTO ALLEGATO ORIGINALE']:
        assert expected in txt, expected
""")

if __name__=='__main__': unittest.main()
