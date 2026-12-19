"""Test locali: python -m unittest discover -s tests -v (dalla cartella android).
I test Bluetooth usano una stampante simulata; non provano il firmware Citizen.
"""
import asyncio
import io
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))

import flet as ft
from PIL import Image
import stampa_escpos as esc
import stampa_ui
import bluetooth_printer as bt
import main as app
import spondisti_locale as db
from spondisti_dati import id_nuovo, normalizza, vuoto
from spondisti_ui import pannello
from scambio_presenze import crea_elenco, crea_esiti, leggi_esiti, serialize

# IBAN di test ottenuto da una struttura sintetica, non usare per pagamenti.
def iban_test():
    bban='X'+'0000000000'+'000000000000'
    return 'IT'+str(98-int('33'+ '0'*22+'182900')%97).zfill(2)+bban

class Page:
    route='/spuntisti'
    height=720
    def __init__(self):self.dialog=None
    def update(self):pass
    def show_dialog(self,d):self.dialog=d
    def pop_dialog(self):self.dialog=None

class FakePrinter:
    address='AA:BB:CC:DD:EE:FF'
    name='Test'
    fail=False
    def invia(self,data,address=None):
        if self.fail:raise OSError('Stampante assente')
        self.payload=data
    def reset(self):self.address=self.name=None
    def seleziona(self,address,name):self.address,self.name=address,name

def controls(root):
    yield root
    for ch in getattr(root,'controls',[]) or []:yield from controls(ch)
    content=getattr(root,'content',None)
    if isinstance(content,ft.Control):yield from controls(content)

def button(root,label):
    for ctl in controls(root):
        if isinstance(ctl,(ft.Button,ft.TextButton,ft.OutlinedButton)):
            c=ctl.content
            if c==label or getattr(c,'value',None)==label:return ctl
    raise AssertionError('Pulsante non trovato: '+label)

class StampaTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{'FLET_APP_STORAGE_DATA':self.tmp.name})
        self.env.start()
        self.config=dict(esc.DEFAULT,ente='Comune di prova',ufficio='Polizia Municipale',
                         beneficiario='Beneficiario di prova',iban=iban_test())
        b=io.BytesIO()
        Image.new('RGBA',(30,28),(0,0,0,255)).save(b,format='PNG')
        self.config['logo']=esc.prepara_logo(b.getvalue())
        self.a=normalizza('anagrafiche',dict(id=id_nuovo(),nome='Màrio',cognome='Rossi'))
        self.p=normalizza('presenze',dict(id=id_nuovo(),spondista_id=self.a['id'],
             giornata_id=1,data='2026-12-18',importo_dovuto='24.50'))
        self.context=dict(giornata_id=1,data='18/12/2026',giornata='Mercato',luogo='Piazza')
    def tearDown(self):
        self.env.stop();self.tmp.cleanup()
    def test_config_persistente_e_iban(self):
        c=esc.salva_config(self.config)
        self.assertEqual(esc.carica_config(),c)
        self.assertEqual(c['iban'],iban_test())
        with self.assertRaises(ValueError):esc.salva_config(dict(c,iban='IT00'))
        with self.assertRaises(ValueError):esc.salva_config(dict(c,causale='{nome.__class__}'))
        self.assertEqual(esc.carica_config(),c)
    def test_comandi_logo_testo_e_importo(self):
        p=esc.prestampato(self.config,self.a,self.p,luogo='Piazza')
        for s in ('ROSSI MÀRIO','24,50',iban_test(),'18/12/2026','PROMEMORIA DI PAGAMENTO'):
            self.assertIn(s.encode('cp858'),p)
        i=p.index(b'\x1dv0\x00')
        self.assertEqual(p[i+4:i+6],b'0\x00') # larghezza 48 byte = 384 punti
        self.assertEqual(int.from_bytes(p[i+6:i+8],'little'),28)
        self.assertIn(b'\x1d!\x11',p)
        self.assertNotIn(b'\x1dV',esc.prova_stampa())
        self.assertNotIn(b'\x1b',esc.testo('a\x1b@b'))
    @patch('bluetooth_printer.sdk',return_value=30)
    def test_ui_conferma_errori_ristampa_e_json(self,_sdk):
        esc.salva_config(self.config)
        d=vuoto();d['anagrafiche']=[self.a];d['presenze']=[self.p];db.salva(d)
        page=Page();printer=FakePrinter()
        root=pannello(page,db.archivio,db.salva,contesto=self.context,luoghi={'1':'Piazza'},printer=printer)
        self.assertFalse(root.controls[2].value)
        b=button(root,'Rossi Màrio · Da consegnare')
        b.on_click(None)
        b=button(root,'Stampa prestampato')
        printer.fail=True
        asyncio.run(b.on_click(SimpleNamespace(control=b)))
        self.assertIsNone(db.archivio()['presenze'][0]['data_consegna'])
        page.pop_dialog()
        printer.fail=False
        asyncio.run(b.on_click(SimpleNamespace(control=b)))
        self.assertIsNone(db.archivio()['presenze'][0]['data_consegna'])
        page.dialog.actions[0].on_click(None) # annulla
        self.assertIsNone(db.archivio()['presenze'][0]['data_consegna'])
        asyncio.run(b.on_click(SimpleNamespace(control=b)))
        page.dialog.actions[1].on_click(None) # conferma
        self.assertEqual(db.archivio()['presenze'][0]['data_consegna'],date.today().isoformat())
        b=button(root,'Ristampa prestampato')
        asyncio.run(b.on_click(SimpleNamespace(control=b)))
        page.dialog.actions[1].on_click(None)
        self.assertEqual(len(db.archivio()['presenze']),1)
        self.assertEqual(db.archivio()['versamenti'],[])
        elenco=crea_elenco('18/12/2026',1,'Piazza','Mercato',[dict(assegnazione_id=1,ditta_id=1,denominazione='Test',posto='1')])
        item=leggi_esiti(serialize(crea_esiti(elenco,set(),db.modifiche())))
        self.assertEqual(item['versione_formato'],3)
        self.assertEqual(item['modifiche_spondisti']['presenze'][0]['data_consegna'],date.today().isoformat())
    def test_scelta_stampante_e_salta(self):
        page=Page();printer=bt.Stampante();calls=[]
        printer.seleziona('AA:BB:CC:DD:EE:FF','Precedente')
        with patch.object(printer,'invia'),patch('bluetooth_printer.sdk',return_value=30),patch('bluetooth_printer.associati',return_value=[('11:22:33:44:55:66','Citizen')]):
            c=stampa_ui.scelta_stampante(page,printer,None,lambda:calls.append('ok'),lambda:calls.append('skip'),lambda:None)
            asyncio.run(c[2].on_click(None))
            c[3].value='11:22:33:44:55:66'
            asyncio.run(c[4].on_click(None))
            c[6].on_click(None)
            self.assertEqual(bt.Stampante().name,'Citizen')
            self.assertEqual(printer.address,'11:22:33:44:55:66')
            c[7].on_click(None)
            self.assertIsNone(printer.address)
            self.assertIsNone(bt.Stampante().address)
            self.assertEqual(calls,['ok','skip'])

    def test_configurazione_stampante_persistente_e_indipendente(self):
        printer=bt.Stampante()
        self.assertIsNone(printer.address)
        printer.seleziona('aa:bb:cc:dd:ee:ff','Citizen')
        self.assertEqual(bt.Stampante().address,'AA:BB:CC:DD:EE:FF')
        esc.salva_config(self.config)
        with self.assertRaises(ValueError):printer.seleziona('invalid','Altro')
        self.assertEqual(bt.Stampante().name,'Citizen')
        printer.reset()
        self.assertIsNone(bt.Stampante().address)
        self.assertEqual(esc.carica_config()['ente'],self.config['ente'])
        from archivio_locale import _folder
        (_folder()/'stampante_bluetooth.json').write_text('invalid')
        broken=bt.Stampante()
        self.assertIsNone(broken.address)
        self.assertTrue(broken.config_error)

    def test_anagrafica_prompt_solo_se_non_configurata(self):
        d=vuoto();d['anagrafiche']=[self.a];db.salva(d)
        class StackPage(Page):
            def __init__(self):self.stack=[]
            @property
            def dialog(self):return self.stack[-1] if self.stack else None
            def show_dialog(self,d):self.stack.append(d)
            def pop_dialog(self):self.stack.pop()
        page=StackPage();printer=bt.Stampante()
        root=pannello(page,db.archivio,db.salva,contesto=self.context,printer=printer)
        button(root,'Nuovo spuntista').on_click(None)
        form=page.dialog
        fields={c.label:c for c in controls(form) if isinstance(c,ft.TextField)}
        fields['Nome *'].value='Da conservare'
        button(form,'Configura stampante Bluetooth').on_click(None)
        chooser=page.dialog
        with patch.object(printer,'invia'),patch('bluetooth_printer.sdk',return_value=30),patch('bluetooth_printer.associati',return_value=[('11:22:33:44:55:66','Citizen')]):
            button(chooser,'Aggiorna dispositivi associati')
            asyncio.run(button(chooser,'Aggiorna dispositivi associati').on_click(None))
            next(c for c in controls(chooser) if isinstance(c,ft.Dropdown)).value='11:22:33:44:55:66'
            asyncio.run(button(chooser,'Connetti e stampa prova').on_click(None))
            button(chooser,'Prova riuscita: usa questa stampante').on_click(None)
        self.assertIs(page.dialog,form)
        self.assertEqual(fields['Nome *'].value,'Da conservare')
        self.assertFalse(button(form,'Configura stampante Bluetooth').visible)
        page.pop_dialog()
        button(root,'Rossi Màrio').on_click(None)
        button(root,'Modifica anagrafica').on_click(None)
        with self.assertRaises(AssertionError):button(page.dialog,'Configura stampante Bluetooth')
        page.pop_dialog()
        printer.reset()
        button(root,'Modifica anagrafica').on_click(None)
        button(page.dialog,'Configura stampante Bluetooth')

    def test_menu_e_apertura_rilevazione_senza_stampante(self):
        class RoutingPage(Page):
            width=400
            def __init__(self):
                super().__init__()
                self.services=[];self.views=[];self.route='/'
            def navigate(self,route):
                self.route=route;self.on_route_change()
        page=RoutingPage()
        elenco=crea_elenco('18/12/2026',1,'Piazza','Mercato',[dict(assegnazione_id=1,ditta_id=1,denominazione='Test',posto='1')])
        import archivio_locale
        archivio_locale.salva(elenco,set())
        with patch('bluetooth_printer.associati') as associati:
            app.main(page)
            button(page.views[-1],'Accedi').on_click(None)
            button(page.views[-1],'Impostazioni').on_click(None)
            self.assertEqual(page.route,'/impostazioni')
            button(page.views[-1],'Stampante Bluetooth').on_click(None)
            self.assertEqual(page.route,'/stampante')
            page.on_view_pop(None)
            self.assertEqual(page.route,'/impostazioni')
            button(page.views[-1],'Prova lettore CIE').on_click(None)
            self.assertEqual(page.route,'/prova-cie')
            page.on_view_pop(None)
            button(page.views[-1],'Dati ente e stampa').on_click(None)
            self.assertEqual(page.route,'/config-stampa')
            page.on_view_pop(None)
            page.on_view_pop(None)
            button(page.views[-1],'Mercatino · Rilevazione presenze').on_click(None)
            button(page.views[-1],'Riprendi bozza non esportata').on_click(None)
            button(page.views[-1],'Apri rilevazione').on_click(None)
            self.assertEqual(page.route,'/presenze')
            associati.assert_not_called()

if __name__=='__main__':unittest.main()
