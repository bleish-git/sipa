"""Regressioni OCR CIE con dati e coordinate sintetici (nessuna foto reale)."""
import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from cie_parser import Line, parse, _date, _label, _residence

def plain(*values):return [Line(x) for x in values]

class CieParserRegressioni(unittest.TestCase):
    def test_etichette_su_due_righe(self):
        front=plain('COGNOME/SURNAME','ESEMPIO','NOME/NAME','MARIO',
                    'CITTADINANZA','NATIONALITY','ITA','SESSO','SEX','M',
                    'LUOGO E DATA DI NASCITA','PLACE AND DATE OF BIRTH','ERICE (TP)',
                    '05.06.1980','EMISSIONE/ISSUING','07.03.2024',
                    'SCADENZA/EXPIRY','05.06.2034')
        d,_,_=parse(front,[])
        for k,v in {'nome':'MARIO','cognome':'ESEMPIO','cittadinanza':'ITA','sesso':'M',
                    'luogo_nascita':'ERICE (TP)','data_nascita':'05/06/1980',
                    'data_emissione':'07/03/2024','data_scadenza':'05/06/2034'}.items():
            self.assertEqual(d[k],v,k)

    def test_traduzione_in_stessa_riga_del_dato(self):
        d,_,_=parse(plain('CITTADINANZA /','NATIONALITY ITA',
                    'SESSO','SEX F','LUOGO E DATA DI NASCITA','PLACE AND DATE OF BIRTH ERICE (TP)',
                    '05 . 06 . 1980','EMISSIONE ISSUING','07 . 03 . 2024',
                    'SCADENZA / EXPIRY','05 . 06 . 2034'),[])
        self.assertEqual(d['luogo_nascita'],'ERICE (TP)')
        self.assertEqual(d['sesso'],'F')
        self.assertEqual(d['cittadinanza'],'ITA')
        self.assertEqual(d['data_emissione'],'07/03/2024')
        self.assertEqual(d['data_scadenza'],'05/06/2034')

    def test_colonne_con_label_e_righe_intercalate(self):
        f=[
            Line('CITTADINANZA',200,20,280,30),Line('SESSO',400,20,436,30),
            Line('NATIONALITY',200,31,280,41),Line('SEX',400,31,422,41),
            Line('ITA',200,44,230,60),Line('M',400,44,415,60),
            Line('EMISSIONE/ISSUING',100,80,240,90),Line('SCADENZA/EXPIRY',400,80,540,90),
            Line('07.03.2024',90,110,190,126),Line('05.06.2034',395,110,490,126)]
        d,_,_=parse(f,[])
        self.assertEqual(d['cittadinanza'],'ITA')
        self.assertEqual(d['sesso'],'M')
        self.assertEqual(d['data_emissione'],'07/03/2024')
        self.assertEqual(d['data_scadenza'],'05/06/2034')

    def test_residenza_label_centrata_e_valore_largo(self):
        b=[Line('INDIRIZZO DI RESIDENZA / RESIDENCE',200,40,400,52),
           Line('VIA ESEMPIO DELLA REPUBBLICA 125/A',45,75,440,92),
           Line('91025 MARSALA (TP)',45,96,260,113),
           Line('CODICE FISCALE / FISCAL CODE',45,120,280,135)]
        d,_,_=parse([],b)
        self.assertEqual(d['residenza_documento'],'VIA ESEMPIO DELLA REPUBBLICA 125/A 91025 MARSALA (TP)')
        self.assertEqual(d['comune'],'MARSALA (TP)')
        self.assertEqual(d['indirizzo'],'VIA ESEMPIO DELLA REPUBBLICA 125/A')

    def test_residenza_tre_righe(self):
        d,_,_=parse([],plain('INDIRIZZO DI RESIDENZA','RESIDENCE','MARSALA (TP)',
                            'VIA ESEMPIO DELLA REPUBBLICA','125/A','CODICE FISCALE'))
        self.assertEqual(d['comune'],'MARSALA (TP)')
        self.assertEqual(d['indirizzo'],'VIA ESEMPIO DELLA REPUBBLICA 125/A')

    def test_residenza_non_dedotta_dalla_nascita(self):
        d,_,_=parse(plain('LUOGO E DATA DI NASCITA','ERICE (TP) 05.06.1980'),plain('CODICE FISCALE'))
        self.assertFalse(d['residenza_documento'])
        self.assertFalse(d['comune'])

    def test_residenza_fallback_se_etichetta_mancante(self):
        d,w,_=parse([],plain('VIA ESEMPIO 27','MARSALA (TP)'))
        self.assertEqual(d['indirizzo'],'VIA ESEMPIO 27')
        self.assertEqual(d['comune'],'MARSALA (TP)')
        self.assertTrue(any('senza etichetta' in x for x in w))

    def test_campi_assenti_non_popolati_con_traduzioni(self):
        d,_,_=parse(plain('CITTADINANZA','NATIONALITY','SESSO','SEX','SCADENZA','EXPIRY'),[])
        self.assertFalse(d['cittadinanza'])
        self.assertFalse(d['sesso'])
        self.assertFalse(d['data_scadenza'])

    def test_date_affiancate_fuse_dall_ocr(self):
        d,_,_=parse(plain('EMISSIONE/ISSUING SCADENZA/EXPIRY','07.03.2024 05.06.2034'),[])
        self.assertEqual(d['data_emissione'],'07/03/2024')
        self.assertEqual(d['data_scadenza'],'05/06/2034')
        d,_,_=parse(plain('EMISSIONE/ISSUING SCADENZA/EXPIRY','07.03.2024'),[])
        self.assertFalse(d['data_emissione'])
        self.assertFalse(d['data_scadenza'])

    def test_date_non_valide(self):
        self.assertEqual(_date('31.02.2024'),'')
        self.assertEqual(_date('07 . 03 . 2024'),'07/03/2024')
        self.assertEqual(_date('07/03/2024'),'07/03/2024')

if __name__=='__main__':unittest.main()
