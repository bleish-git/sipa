"""Formattazione ESC/POS CMP-20II (58 mm, 384 dot, Font A 32 colonne).
Indipendente da Android; nessuna modifica al protocollo SIPA.
"""
import base64
import io
import json
import os
import re
import textwrap
import unicodedata
from datetime import date
from decimal import Decimal
from string import Formatter
from archivio_locale import _folder

DEFAULT = dict(ente='', ufficio='', beneficiario='', iban='',
               causale='Mercatino - Spuntista - {nominativo} - Presenza del {data_presenza}',
               footer='Conservare la ricevuta del versamento.', logo='')
FIELDS = {'nominativo', 'nome', 'cognome', 'data_presenza', 'mercato', 'luogo'}
MAX_IMAGE = 8 * 1024 * 1024

def normalizza_iban(value):
    iban = ''.join(value.upper().split())
    if not re.fullmatch(r'IT[0-9]{2}[A-Z][0-9]{10}[A-Z0-9]{12}', iban):
        raise ValueError('Inserire un IBAN italiano completo (27 caratteri).')
    expanded = ''.join(str(ord(c)-55) if c.isalpha() else c for c in iban[4:]+iban[:4])
    if int(expanded) % 97 != 1:
        raise ValueError('IBAN non valido (controllo MOD 97).')
    return iban

def prepara_logo(raw):
    from PIL import Image, ImageOps
    if not raw or len(raw)>MAX_IMAGE:
        raise ValueError('Immagine mancante o superiore a 8 MB.')
    with Image.open(io.BytesIO(raw)) as im:
        if im.width * im.height > 16_000_000:
            raise ValueError('Immagine troppo grande.')
        im = ImageOps.exif_transpose(im).convert('RGBA')
        im.thumbnail((192, 160), Image.Resampling.LANCZOS)
        bg = Image.new('RGBA',im.size,'white')
        bg.alpha_composite(im)
        im = bg.convert('L').point(lambda p: 0 if p < 180 else 255).convert('1')
        buf = io.BytesIO()
        im.save(buf, format='PNG')
        return base64.b64encode(buf.getvalue()).decode('ascii')

def valida_config(config):
    out = {}
    for key, limit in [('ente',150),('ufficio',150),('beneficiario',150),
                       ('iban',60),('causale',500),('footer',300)]:
        value = str(config.get(key,'')).strip()
        if len(value)>limit:
            raise ValueError('Campo troppo lungo: '+key)
        if key != 'footer' and not value:
            raise ValueError('Campo obbligatorio: '+key)
        out[key] = value
    out['iban'] = normalizza_iban(out['iban'])
    for _, field, spec, conv in Formatter().parse(out['causale']):
        if field is not None and (field not in FIELDS or spec or conv):
            raise ValueError('Variabile causale non consentita: '+str(field))
    logo = config.get('logo','')
    out['logo'] = prepara_logo(base64.b64decode(logo, validate=True)) if logo else ''
    return out

def carica_config():
    path = _folder()/'stampa_ente.json'
    if not path.exists():
        return DEFAULT.copy()
    return dict(DEFAULT, **json.loads(path.read_text(encoding='utf-8')))

def salva_config(config):
    config = valida_config(config)
    path = _folder()/'stampa_ente.json'
    tmp = path.with_suffix('.tmp')
    with tmp.open('w',encoding='utf-8') as f:
        json.dump(config,f,ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,path)
    return config

def testo(value):
    # Nessun comando di controllo può provenire da dati utente/importati.
    value = unicodedata.normalize('NFC',str(value))
    value = ''.join(c if c.isprintable() else ' ' for c in value)
    value = value.replace('’',"'").replace('–','-').replace('—','-')
    return value.encode('cp858',errors='replace')

class EscPos:
    def __init__(self):
        # ESC @, seleziona Font A, tabella CP858 Citizen (9).
        self.buf = bytearray(b'\x1b@\x1bM\x00\x1bt\x09')
    def line(self, value='', align=0, bold=False, wide=False, tall=False):
        self.buf.extend(bytes([27,97,align,27,69,int(bold),29,33,(16 if wide else 0)|(1 if tall else 0)]))
        width=16 if wide else 32
        safe=testo(value).decode('cp858')
        for line in textwrap.wrap(safe,width=width) or ['']:
            self.buf.extend(testo(line)+b'\n')
        self.buf.extend(b'\x1d!\x00\x1bE\x00')
    def divider(self):
        self.line('-'*32)
    def logo(self, encoded):
        from PIL import Image
        if not encoded:
            return
        with Image.open(io.BytesIO(base64.b64decode(encoded))) as im:
            im = im.convert('1')
            # Canvas 384 dot per il centraggio indipendente dall'implementazione ESC a.
            canvas=Image.new('1',(384,im.height),1)
            canvas.paste(im,((384-im.width)//2,0))
            # PIL: 1=bianco; ESC/POS: 1=nero.
            bits=bytes(x^255 for x in canvas.tobytes())
            self.buf.extend(b'\x1ba\x00\x1dv0\x00'+(48).to_bytes(2,'little')+
                            im.height.to_bytes(2,'little')+bits+b'\n')
    def finish(self):
        return bytes(self.buf+b'\x1ba\x00\n\n\n')

def prova_stampa(logo=""):
    p=EscPos()
    p.logo(logo)
    p.line('SIPAdroid 0.3.2',1,True,tall=True)
    p.line('PROVA DI STAMPA',1,True)
    p.line('à è é ì ò ù  € 24,00',1)
    p.divider()
    return p.finish()

def prestampato(config, anagrafica, presenza, mercato='', luogo=''):
    c=valida_config(config)
    nominativo=anagrafica['cognome']+' '+anagrafica['nome']
    giorno=date.fromisoformat(presenza['data']).strftime('%d/%m/%Y')
    values=dict(nominativo=nominativo,nome=anagrafica['nome'],cognome=anagrafica['cognome'],
                data_presenza=giorno,mercato=mercato,luogo=luogo)
    p=EscPos()
    p.logo(c['logo'])
    p.line(c['ente'].upper(),1,True,tall=True)
    p.line(c['ufficio'],1,True)
    p.divider()
    p.line('MERCATINO',1,True,tall=True)
    p.line('PROMEMORIA DI PAGAMENTO',1,True)
    p.divider()
    p.line('Data presenza: '+giorno)
    if luogo: p.line('Luogo: '+luogo)
    p.line('Spuntista:',bold=True)
    p.line(nominativo.upper(),bold=True)
    p.divider()
    p.line('IMPORTO DA VERSARE',1,True)
    p.line('€ '+format(Decimal(presenza['importo_dovuto']),'.2f').replace('.',','),1,True,wide=True,tall=True)
    p.divider()
    p.line('Beneficiario',bold=True)
    p.line(c['beneficiario'])
    p.line('IBAN',bold=True)
    p.line(c['iban'],bold=True)
    p.line('Causale',bold=True)
    p.line(c['causale'].format_map(values))
    p.divider()
    if c['footer']: p.line(c['footer'],1)
    p.line('NON COSTITUISCE QUIETANZA DI PAGAMENTO',1,True)
    p.line('SIPAdroid',1)
    return p.finish()
