"""Regression tests for the commercial activity update."""
import unittest
from test_attivita_073 import AttivitaTest


class Versione076(unittest.TestCase):
    run_isolated = AttivitaTest.run_isolated

    def test_password(self):
        from password_policy import valid_password
        self.assertTrue(valid_password('Abcdefg1'))
        self.assertTrue(valid_password('UnaPassword123!'))
        for value in ('abcdefghi', '123456789', 'Abcde1!', '', None):
            self.assertFalse(valid_password(value))

    def test_filter_sequence_and_status(self):
        self.run_isolated("""
from datetime import date,timedelta
from pathlib import Path
import os
from alembic import command
from sqlalchemy.orm import Session
import database
from schema import config
database.BASE_DIR=Path(os.environ['SIPA_TARGET_CONFIG']).parent
command.upgrade(config(),'head')
database.init_database()
from security import set_password
with Session(database.engine) as s:
    user=database.User(username='test',role='admin',active=True)
    try: set_password(user,'abcdefgh')
    except ValueError: pass
    else: raise AssertionError('password without number')
    set_password(user,'Abcdefg1')
    s.add(user);s.flush();uid=user.id;s.commit()
import attivita as a
from stampa_attivita import stampa_pdf
from pypdf import PdfReader
def add(numero,nome,**kw):
    return a.salva(uid,'test',dict(numero_fascicolo=numero,nome=nome,**kw))
assert a.prossimo_fascicolo(uid,2027)=='1/2027'
legacy=add('2027.007','ALFA LEGACY')
latest=add('1000/2027','ALFA NUOVA',protocollo_cessazione='12/2027')
other=add('2/2026','ALFA ALTRO ANNO')
manual=add('ABC/2027','BETA MANUALE')
no_year=add('ARCHIVIO','ALFA NON CLASSIFICATO')
assert a.prossimo_fascicolo(uid,2027)=='1001/2027'
assert a.prossimo_fascicolo(uid,2026)=='3/2026'
for num in ('7/2027','2027.007','01000/2027'):
    try: add(num,'DUPLICATO')
    except ValueError: pass
    else: raise AssertionError(num)
assert {r['id'] for r in a.elenco(uid,anno='2027')}=={legacy,latest,manual}
assert {r['id'] for r in a.elenco(uid,'alfa','Tutte',2027)}=={legacy,latest}
assert {r['id'] for r in a.elenco(uid,'alfa','Cessata',2027)}=={latest}
for year in (None,'','  ','Tutti','tutti'):
    assert {r['id'] for r in a.elenco(uid,anno=year)}=={legacy,latest,other,manual,no_year}
    assert {r['id'] for r in a.elenco(uid,'alfa','Tutte',year)}=={legacy,latest,other,no_year}
assert {2027,2026}<=set(a.anni_fascicoli(uid))
fmt=lambda d:d.strftime('%d/%m/%Y')
future=fmt(date.today()+timedelta(days=10))
today=fmt(date.today())
for protocol,data,expected in [('12/2027',future,'Attiva'),('',future,'Attiva'),('  ',future,'Attiva'),('',today,'Cessata'),('12/2027',today,'Cessata'),('12/2027','','Cessata'),('  ','','Attiva'),('','','Attiva')]:
    a.salva(uid,'test',dict(numero_fascicolo='1000/2027',nome='ALFA NUOVA',protocollo_cessazione=protocol,data_cessazione=data),latest)
    assert a.dettaglio(uid,latest)['stato']==expected
# Una cessazione futura con protocollo non annulla né una futura
# apertura né una sospensione già in corso.
from types import SimpleNamespace
item=SimpleNamespace(id=latest,data_cessazione=date.today()+timedelta(days=10),
                     protocollo_cessazione='12/2027',data_inizio=date.today()+timedelta(days=1))
assert a.stato(item,sospese=set())=='Da iniziare'
item.data_inizio=date.today()
assert a.stato(item,sospese={latest})=='Sospesa'
pdf=database.BASE_DIR/'filtered.pdf'
stampa_pdf(a.elenco(uid,'alfa','Tutte',2027),ricerca='alfa',destinazione=pdf,anno='2027')
reader=PdfReader(pdf)
txt=' '.join(page.extract_text() for page in reader.pages)
assert 'ALFA LEGACY' in txt and 'ALFA NUOVA' in txt and '2027' in txt,txt
assert all(x not in txt for x in ('ALFA ALTRO ANNO','BETA MANUALE','ALFA NON CLASSIFICATO')),txt
assert 'attività commerciali' in txt.lower(),txt
for year in (None,'','   ','Tutti'):
    pdf=database.BASE_DIR/'all-years.pdf'
    stampa_pdf(a.elenco(uid,anno=year),destinazione=pdf,anno=year)
    txt=' '.join(page.extract_text() for page in PdfReader(pdf).pages)
    assert 'Anno fascicolo: Tutti' in txt,txt
    assert all(x in txt for x in ('ALFA LEGACY','ALFA NUOVA','ALFA ALTRO ANNO','BETA MANUALE','ALFA NON CLASSIFICATO')),txt
""")
