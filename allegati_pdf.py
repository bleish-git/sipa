"""Converte allegati comuni e li aggiunge al PDF del fascicolo. Nessun upload."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import shutil
import subprocess
from xml.sax.saxutils import escape

from pypdf import PdfReader, PdfWriter

_IMAGE={'.jpg','.jpeg','.png','.tif','.tiff','.bmp','.gif','.webp'}
_OFFICE={'.doc','.docx','.odt','.xls','.xlsx','.ods','.ppt','.pptx','.odp','.rtf'}
_TEXT={'.txt','.csv','.log'}

def _libreoffice():
    for name in ('libreoffice','soffice'):
        exe=shutil.which(name)
        if exe: return exe
    for root in (os.environ.get('ProgramFiles'),os.environ.get('ProgramFiles(x86)')):
        if root:
            candidate=Path(root)/'LibreOffice/program/soffice.exe'
            if candidate.is_file(): return str(candidate)
    raise ValueError('LibreOffice non disponibile: installarlo o allegare una copia PDF.')

def _converti(nome,raw,work):
    suffix=Path(nome).suffix.lower()
    if suffix=='.pdf':
        return raw
    if suffix in _IMAGE:
        from PIL import Image,ImageSequence,ImageOps
        from reportlab.pdfgen import canvas
        from reportlab.lib.pagesizes import A4,landscape
        from reportlab.lib.utils import ImageReader
        stream=BytesIO()
        c=canvas.Canvas(stream,pagesize=A4)
        with Image.open(BytesIO(raw)) as im:
            for frame in ImageSequence.Iterator(im):
                frame=ImageOps.exif_transpose(frame.copy()).convert('RGBA')
                fondo=Image.new('RGB',frame.size,'white')
                fondo.paste(frame,mask=frame.getchannel('A'))
                w,h=fondo.size
                pw,ph=landscape(A4) if w>h else A4
                c.setPageSize((pw,ph))
                scale=min((pw-48)/w,(ph-48)/h)
                c.drawImage(ImageReader(fondo),(pw-w*scale)/2,(ph-h*scale)/2,w*scale,h*scale)
                c.showPage()
        c.save()
        return stream.getvalue()
    if suffix in _TEXT:
        from reportlab.platypus import SimpleDocTemplate,Paragraph
        from reportlab.lib.styles import getSampleStyleSheet
        try: content=raw.decode('utf-8-sig')
        except UnicodeDecodeError: content=raw.decode('cp1252')
        stream=BytesIO()
        style=getSampleStyleSheet()['BodyText']
        story=[Paragraph(escape(line) or '&nbsp;',style) for line in content.splitlines()]
        SimpleDocTemplate(stream).build(story or [Paragraph('Documento vuoto',style)])
        return stream.getvalue()
    if suffix in _OFFICE:
        src=work/('documento'+suffix)
        src.write_bytes(raw)
        profile=(work/'profilo').resolve()
        result=subprocess.run([_libreoffice(),'-env:UserInstallation='+profile.as_uri(),'--headless',
            '--convert-to','pdf','--outdir',str(work),str(src)],capture_output=True,timeout=120)
        out=work/'documento.pdf'
        if result.returncode or not out.is_file(): raise ValueError('Conversione LibreOffice non riuscita.')
        return out.read_bytes()
    raise ValueError('Formato non convertibile automaticamente: allegare una copia PDF.')

def unisci_scheda(scheda, target, documenti):
    """documenti genera (titolo segnalibro,nome,bytes), in ordine di fascicolo."""
    target=Path(target)
    with TemporaryDirectory(prefix='.sipa_pdf_',dir=target.parent) as tmp:
        tmp=Path(tmp)
        writer=PdfWriter()
        writer.append(str(scheda),outline_item='Scheda attività commerciale',import_outline=False)
        errori=[]
        for i,(titolo,nome,raw) in enumerate(documenti):
            try:
                work=tmp/str(i)
                work.mkdir()
                converted=_converti(nome,raw,work)
                reader=PdfReader(BytesIO(converted))
                if reader.is_encrypted and not reader.decrypt(''):
                    raise ValueError('PDF protetto da password.')
                if not reader.pages: raise ValueError('PDF senza pagine.')
                writer.append(reader,outline_item=titolo,import_outline=False)
            except Exception as exc:
                errori.append(f'{nome}: {exc}')
        if errori:
            raise ValueError('Esportazione completa non riuscita. Allegati da verificare: '+'; '.join(errori))
        writer.add_metadata({'/Title':'Scheda attività commerciale'})
        result=tmp/'completo.pdf'
        with result.open('wb') as f: writer.write(f)
        os.replace(result,target)
