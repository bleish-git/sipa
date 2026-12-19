"""Test con dati sintetici, senza foto di documenti reali."""
import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from cie_parser import Line, parse, check_digit, valid_cf, dati_spuntista, _residence
import flet as ft
import flet_camera as fc
import flet_permission_handler as ph
from cie_ui import acquisisci_cie

def mrz():
    number='ZZ00000ZZ'
    a='C<ITA'+number+check_digit(number)+'<'*15
    birth='900415';expiry='340415'
    b=birth+check_digit(birth)+'M'+expiry+check_digit(expiry)+'ITA'+'<'*11
    b+=check_digit(a[5:]+b[:7]+b[8:15]+b[18:29])
    c='ESEMPIO<<NOME'.ljust(30,'<')
    return [Line(x) for x in (a,b,c)]

def front():
    return [Line(x) for x in ['COMUNE / MUNICIPALITY','MARSALA','COGNOME / SURNAME','ESEMPIO',
        'NOME / NAME','NOME','LUOGO E DATA DI NASCITA / PLACE AND DATE OF BIRTH','MARSALA (TP) 15/04/1990',
        'EMISSIONE / ISSUING','10/03/2024','SCADENZA / EXPIRY','15/04/2034','ZZ00000ZZ']]

def back():
    return [Line('RESIDENZA / RESIDENCE'),Line('MARSALA (TP)'),Line('VIA ESEMPIO 10')]+mrz()

class Parser(unittest.TestCase):
    def test_complete(self):
        d,w,ok=parse(front(),back())
        self.assertTrue(ok)
        for k,v in {'nome':'NOME','cognome':'ESEMPIO','numero_cie':'ZZ00000ZZ','data_nascita':'15/04/1990',
                    'data_emissione':'10/03/2024','data_scadenza':'15/04/2034','comune_rilascio':'MARSALA',
                    'luogo_nascita':'MARSALA (TP)','comune':'MARSALA (TP)','indirizzo':'VIA ESEMPIO 10'}.items():
            self.assertEqual(d[k],v,k)
        self.assertEqual(w,[])
    def test_mrz_corrupt(self):
        lines=mrz();lines[0]=Line(lines[0].text[:14]+'9'+lines[0].text[15:])
        # Pick an incorrect checksum even if the original was 9.
        if lines[0].text==mrz()[0].text:lines[0]=Line(lines[0].text[:14]+'8'+lines[0].text[15:])
        d,w,ok=parse([],lines)
        self.assertFalse(ok);self.assertEqual(d['numero_cie'],'');self.assertTrue(w)
    def test_conflict(self):
        lines=[Line('AA11111AA') if ln.text=='ZZ00000ZZ' else ln for ln in front()]
        d,w,ok=parse(lines,mrz());self.assertTrue(ok);self.assertEqual(d['numero_cie'],'AA11111AA')
        self.assertTrue(any('Numero CIE' in x for x in w))
    def test_mrz_only(self):
        d,w,ok=parse([],mrz());self.assertTrue(ok);self.assertEqual(d['numero_cie'],'ZZ00000ZZ')
        self.assertEqual(d['data_emissione'],'');self.assertEqual(d['luogo_nascita'],'')
    def test_empty(self):
        d,w,ok=parse([],[]);self.assertFalse(ok);self.assertFalse(any(d.values()))
    def test_cf(self):
        # Codice sintetico usato soltanto per verificare il checksum.
        stem='ZZZZZZ90A01Z999'
        variants=[stem+c for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ']
        self.assertEqual(sum(valid_cf(x) for x in variants),1)
    def test_residence(self):
        self.assertEqual(_residence('MARSALA (TP) - VIA ESEMPIO 10'),('MARSALA (TP)','VIA ESEMPIO 10'))
        self.assertEqual(_residence('VIA ESEMPIO 10'),('','VIA ESEMPIO 10'))
        self.assertEqual(_residence('INFORMAZIONE ILLEGGIBILE'),('',''))
    def test_spuntista_mapping(self):
        d,_,_=parse(front(),back());m=dati_spuntista(d)
        self.assertEqual(set(m),{'nome','cognome','comune','indirizzo'})
        self.assertNotIn('numero_cie',m)
        self.assertNotIn('partita_iva',m)
    def test_geometry(self):
        lines=[Line('COGNOME / SURNAME',100,20,220,30),Line('NOME / NAME',100,60,220,70),
               Line('ESEMPIO',100,32,180,48),Line('NOME TEST',100,72,200,88)]
        d,_,_=parse(lines,[])
        self.assertEqual(d['cognome'],'ESEMPIO');self.assertEqual(d['nome'],'NOME TEST')

class Page:
    height=720
    route='/spuntisti'
    def __init__(self):self.stack=[]
    def show_dialog(self,d):self.stack.append(d)
    def pop_dialog(self):return self.stack.pop()
    def update(self):pass

def walk(c):
    yield c
    for v in getattr(c,'controls',[]) or []:yield from walk(v)
    content=getattr(c,'content',None)
    if isinstance(content,ft.Control):yield from walk(content)

class UI(unittest.IsolatedAsyncioTestCase):
    async def test_permission_denied(self):
        page=Page();received=[]
        p=SimpleNamespace(request=AsyncMock(return_value=SimpleNamespace(name='DENIED')))
        await acquisisci_cie(page,p,received.append)
        self.assertEqual(page.stack[-1].title.value,'Fotocamera non disponibile')
        self.assertFalse(received)

    async def test_flow(self):
        page=Page();received=[]
        p=SimpleNamespace(request=AsyncMock(return_value=SimpleNamespace(name='GRANTED')))
        camera=SimpleNamespace(lens_direction=fc.CameraLensDirection.BACK)
        async def start(self):
            await self.on_stream_image(SimpleNamespace(bytes=b'synthetic-test-frame'))
        with patch.object(fc.Camera,'get_available_cameras',AsyncMock(return_value=[camera])), \
             patch.object(fc.Camera,'initialize',AsyncMock()), \
             patch.object(fc.Camera,'supports_image_streaming',AsyncMock(return_value=True)), \
             patch.object(fc.Camera,'start_image_stream',start), \
             patch.object(fc.Camera,'stop_image_stream',AsyncMock()), \
             patch('cie_ocr_android.riconosci',side_effect=[front(),back()]):
            await acquisisci_cie(page,p,received.append)
            d=page.stack[-1]
            controls=list(walk(d.content))
            front_btn=next(x for x in controls if isinstance(x,ft.Button) and x.content=='Acquisisci fronte')
            back_btn=next(x for x in controls if isinstance(x,ft.Button) and x.content=='Acquisisci retro')
            self.assertTrue(back_btn.disabled)
            await front_btn.on_click(None);self.assertFalse(back_btn.disabled)
            self.assertFalse(received)
            await back_btn.on_click(None)
            d.actions[1].on_click(None)
            confirm=next(x for x in walk(d.content) if isinstance(x,ft.Checkbox))
            self.assertTrue(d.actions[1].disabled)
            confirm.value=True;confirm.on_change(None)
            d.actions[1].on_click(None)
            self.assertEqual(received[0]['nome'],'NOME')
            self.assertEqual(received[0]['indirizzo'],'VIA ESEMPIO 10')
            self.assertEqual(page.stack,[])

    async def test_spuntista_no_save_until_confirm(self):
        from spondisti_ui import pannello
        from spondisti_dati import vuoto
        page=Page();archive=vuoto();saved=[]
        def save(delta):
            saved.append(delta)
            archive['anagrafiche'].extend(delta['anagrafiche'])
        panel=pannello(page,lambda:archive,save,permission=object())
        new=next(x for x in walk(panel) if isinstance(x,ft.Button) and x.content=='Nuovo spuntista')
        new.on_click(None)
        dialog=page.stack[-1]
        fields={x.label:x for x in walk(dialog.content) if isinstance(x,ft.TextField)}
        fields['Nome *'].value='MANUALE'
        fields['Partita IVA'].value='12345678901'
        scan=next(x for x in walk(dialog.content) if isinstance(x,ft.OutlinedButton) and x.content=='Acquisisci da CIE')
        async def fake(*args):
            args[-1]({'nome':'NOME','cognome':'ESEMPIO','comune':'MARSALA','indirizzo':'VIA ESEMPIO 10','numero_cie':'ZZ00000ZZ'})
        with patch('cie_ui.acquisisci_cie',fake):
            await scan.on_click(None)
        self.assertEqual(fields['Nome *'].value,'MANUALE')
        self.assertEqual(fields['Cognome *'].value,'ESEMPIO')
        self.assertEqual(fields['Partita IVA'].value,'12345678901')
        self.assertFalse(saved)
        dialog.actions[-1].on_click(None)
        self.assertEqual(len(saved),1)
        self.assertNotIn('numero_cie',saved[0]['anagrafiche'][0])
        self.assertEqual(saved[0]['anagrafiche'][0]['indirizzo'],'VIA ESEMPIO 10')
