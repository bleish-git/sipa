"""Verifiche fiscali, duplicati e fascicolo PDF completo."""
import unittest
import test_attivita_073

class Versione075(unittest.TestCase):
    run_isolated=test_attivita_073.AttivitaTest.run_isolated
    def test_fiscale(self):
        from controlli_fiscali import verifica_fiscale,normalizza_fiscale,similarita,DISPARI
        self.assertIsNone(verifica_fiscale('IT01234567897')[1])
        self.assertIsNotNone(verifica_fiscale('01234567890')[1])
        self.assertIsNotNone(verifica_fiscale('00000000000')[1])
        self.assertIsNone(verifica_fiscale('rssmra85t10a562s')[1])
        self.assertIsNotNone(verifica_fiscale('RSSMRA85T10A562X')[1])
        v='RSSMRA85T10A56N'
        check=chr(65+sum(DISPARI[c] if i%2==0 else int(c) if c.isdigit() else ord(c)-65 for i,c in enumerate(v))%26)
        self.assertIsNone(verifica_fiscale(v+check)[1])
        self.assertIsNone(verifica_fiscale('')[1])
        self.assertEqual(normalizza_fiscale('it 01234567897'),'01234567897')
        self.assertGreaterEqual(similarita('ALFA S.R.L.','Alfa SRL',True),.82)
        self.assertEqual(similarita('Rossi Mario','Mario Rossi'),1)
        self.assertLess(similarita('Rossi Mario','Luigi Bianchi'),.84)
    def test_fascicolo(self):
        self.run_isolated("""
from pathlib import Path
from datetime import date
from io import BytesIO
import os
from alembic import command
from sqlalchemy.orm import Session
from sqlalchemy import text
from reportlab.pdfgen import canvas
from PIL import Image
from pypdf import PdfReader
import database
from schema import config,HEAD
database.BASE_DIR=Path(os.environ['SIPA_TARGET_CONFIG']).parent
command.upgrade(config(),'head')
assert HEAD=='0011_tipo_provvedimento'
database.init_database()
with Session(database.engine) as s:
    user=database.User(username='test',role='admin',active=True,salt=b'x',password_hash=b'x')
    s.add(user);s.flush();uid=user.id;s.commit()
import attivita as a, attivita_provvedimenti as p
from stampa_attivita import stampa_scheda,stampa_pdf
v={'nome':'alfa s.r.l.','titolare':'Mario Rossi','partita_iva_cf':'IT01234567897','numero_fascicolo':'2026.001','indirizzo':'Via Roma'}
aid=a.salva(uid,'test',v)
r=a.dettaglio(uid,aid)
assert r['nome']=='ALFA S.R.L.' and r['partita_iva_cf']=='01234567897'
assert not a.controlli_salvataggio(uid,v,aid)['matches']
r2=dict(v,nome='Alfa SRL',titolare='Rossi Mario',numero_fascicolo='2026.002')
matches=a.controlli_salvataggio(uid,r2)['matches']
assert len(matches)==1 and matches[0]['fiscale'] and len(matches[0]['motivi'])==3
a.salva(uid,'test',r2)
try: a.salva(uid,'test',dict(r2,numero_fascicolo='2026.003',partita_iva_cf='01234567890'))
except ValueError: pass
else: raise AssertionError('invalid identifier accepted')
with database.engine.begin() as c:
    c.execute(text("UPDATE attivita_economiche SET partita_iva_cf='01234567890' WHERE id=:id"),{'id':aid})
legacy=a.dettaglio(uid,aid)
assert a.controlli_salvataggio(uid,legacy,aid)['avviso_storico']
a.salva(uid,'test',legacy,aid)
p1=p.salva(uid,'test',aid,{'data':'01/01/2026','tipologia':'SCIA','stato':'Attivo','protocollo':'1234/2026','descrizione':'Apertura'})
assert p.riepilogo(p.elenco(uid,aid)).startswith('• ')
stream=BytesIO()
can=canvas.Canvas(stream)
can.drawString(60,700,'PAGINA ALLEGATA UNO')
can.showPage()
can.drawString(60,700,'PAGINA ALLEGATA DUE')
can.showPage();can.save()
p.carica(uid,'test',aid,p1,'atto.pdf',stream.getvalue())
img=BytesIO()
Image.new('RGB',(100,150),'orange').save(img,'PNG')
p.carica(uid,'test',aid,p1,'immagine.png',img.getvalue())
p.carica(uid,'test',aid,p1,'nota.txt',b'TESTO DOCUMENTO ALLEGATO')
out=database.BASE_DIR/'scheda.pdf'
stampa_scheda(uid,aid,out)
f=PdfReader(out)
assert len(f.pages)==5,len(f.pages)
txt=' '.join(page.extract_text() for page in f.pages)
for expected in ['Scheda attività commerciale','1234/2026','PAGINA ALLEGATA UNO','PAGINA ALLEGATA DUE','TESTO DOCUMENTO ALLEGATO','immagine.png']:
    assert expected in txt,expected
for unexpected in ['SIPA —','Inizio attività','Cessazione','Altri dati']:
    assert unexpected not in txt,unexpected
assert f.metadata.title=='Scheda attività commerciale'
original=out.read_bytes()
p.carica(uid,'test',aid,p1,'file.bin',b'xyz')
try: stampa_scheda(uid,aid,out)
except ValueError as e: assert 'file.bin' in str(e)
else: raise AssertionError('unsupported file silently skipped')
assert out.read_bytes()==original
""")

if __name__=='__main__': unittest.main()
