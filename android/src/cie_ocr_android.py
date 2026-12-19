"""OCR Android ML Kit Latin incorporato; immagini solo in memoria."""
import io
import time
from PIL import Image, ImageOps
from cie_parser import Line, _label, _mrz, parse

def riconosci(raw, lato):
    if lato not in ('fronte','retro'):raise ValueError('Lato non valido.')
    if not raw or len(raw)>20*1024*1024:raise ValueError('Fotogramma non valido.')
    from jnius import autoclass, cast, detach
    recognizer=None
    bitmap=None
    try:
        # Normalizza eventuale EXIF e limita l'uso di memoria. Nessun file temporaneo.
        with Image.open(io.BytesIO(raw)) as im:
            im=ImageOps.exif_transpose(im).convert('RGB')
            if min(im.size)<480:raise ValueError('Risoluzione insufficiente: riprovare.')
            im.thumbnail((2600,2600))
            with io.BytesIO() as buf:
                im.save(buf,format='JPEG',quality=95)
                encoded=bytearray(buf.getvalue())
        factory=autoclass('android.graphics.BitmapFactory')
        bitmap=factory.decodeByteArray(encoded,0,len(encoded))
        if bitmap is None:raise ValueError('Fotogramma non decodificabile.')
        options=autoclass('com.google.mlkit.vision.text.latin.TextRecognizerOptions')
        recognizer=autoclass('com.google.mlkit.vision.text.TextRecognition').getClient(options.DEFAULT_OPTIONS)
        input_image=autoclass('com.google.mlkit.vision.common.InputImage')
        best=[];best_score=-1
        for rotation in (0,90,270,180):
            task=recognizer.process(input_image.fromBitmap(bitmap,rotation))
            deadline=time.monotonic()+12
            while not task.isComplete():
                if time.monotonic()>deadline:raise TimeoutError('OCR non completato.')
                time.sleep(.04)
            if not task.isSuccessful():raise RuntimeError('Riconoscimento OCR non riuscito.')
            result=cast('com.google.mlkit.vision.text.Text',task.getResult())
            blocks=result.getTextBlocks();lines=[]
            for i in range(blocks.size()):
                block=cast('com.google.mlkit.vision.text.Text$TextBlock',blocks.get(i))
                raw_lines=block.getLines()
                for j in range(raw_lines.size()):
                    line=cast('com.google.mlkit.vision.text.Text$Line',raw_lines.get(j))
                    rect=line.getBoundingBox()
                    if rect is not None:
                        lines.append(Line(str(line.getText()),rect.left,rect.top,rect.right,rect.bottom))
            lines.sort(key=lambda ln:(ln.y,ln.x))
            if lato=='fronte':
                vals,_,_=parse(lines,[])
                score=sum(bool(vals[k]) for k in ('nome','cognome','numero_cie','data_nascita','data_emissione','data_scadenza','luogo_nascita'))
                enough=score>=6
            else:
                vals,_,valid=parse([],lines)
                score=5*valid+sum(bool(vals[k]) for k in ('codice_fiscale','residenza_documento'))
                enough=valid and score>=7
            if score>best_score:best,best_score=lines,score
            if enough:break
        return best
    finally:
        if recognizer is not None:
            try:recognizer.close()
            except Exception:pass
        # Il GC Android rilascia il bitmap anche in caso di timeout di una Task.
        bitmap=None
        try:detach()
        except Exception:pass
