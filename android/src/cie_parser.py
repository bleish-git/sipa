"""Parser CIE indipendente da Android/Flet/archivi. Non certifica autenticità."""
from dataclasses import dataclass
from datetime import date
import re
import unicodedata

FIELDS = {
    'cognome':'Cognome', 'nome':'Nome', 'numero_cie':'Numero CIE',
    'data_nascita':'Data di nascita', 'luogo_nascita':'Luogo di nascita',
    'data_emissione':'Data emissione', 'data_scadenza':'Data scadenza',
    'comune_rilascio':'Comune di rilascio', 'sesso':'Sesso',
    'cittadinanza':'Cittadinanza', 'codice_fiscale':'Codice fiscale',
    'comune':'Comune di residenza', 'indirizzo':'Indirizzo e civico',
    'residenza_documento':'Residenza letta sul retro (testo originale)',
}

@dataclass(frozen=True)
class Line:
    text: str
    x: int = 0
    y: int = 0
    right: int = 0
    bottom: int = 0

DATE_RE = r'(?<!\d)(\d{1,2})[./ -](\d{1,2})[./ -](\d{4})(?!\d)'
SERIAL_RE = r'(?<![A-Z0-9])([A-Z]{2}\d{5}[A-Z]{2})(?![A-Z0-9])'
CF_RE = r'(?<![A-Z0-9])([A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z])(?![A-Z0-9])'
LABELS = {
    'cognome':r'COGNOME(?:\s*[/|]\s*SURNAME)?',
    'nome':r'NOME(?:\s*[/|]\s*(?:GIVEN NAMES?|NAME))?',
    'nascita':r'(?:LUOGO\s+E\s+DATA\s+DI\s+NASCITA|LUOGO\s+DI\s+NASCITA|DATA\s+DI\s+NASCITA)(?:\s*[/|]\s*(?:PLACE AND DATE OF BIRTH|PLACE OF BIRTH|DATE OF BIRTH))?',
    'data_emissione':r'(?:DATA\s+DI\s+EMISSIONE|EMISSIONE|RILASCIO)(?:\s*[/|]\s*(?:ISSUING DATE|DATE OF ISSUE|ISSUE DATE|ISSUING|ISSUE))?',
    'data_scadenza':r'(?:DATA\s+DI\s+SCADENZA|SCADENZA)(?:\s*[/|]\s*(?:DATE OF EXPIRY|EXPIRY DATE|EXPIRATION DATE|EXPIRY))?',
    'comune_rilascio':r'(?:COMUNE DI RILASCIO|COMUNE DI|COMUNE|MUNICIPALIT[ÀA])(?:\s*[/|]\s*(?:MUNICIPALITY|ISSUING AUTHORITY))?',
    'sesso':r'SESSO(?:\s*[/|]\s*SEX)?',
    'cittadinanza':r'CITTADINANZA(?:\s*[/|]\s*NATIONALITY)?',
    'codice_fiscale':r'CODICE FISCALE(?:\s*[/|]\s*(?:FISCAL CODE|TAX CODE))?',
    'residenza_documento':r'(?:INDIRIZZO DI RESIDENZA|RESIDENZA)(?:\s*[/|]\s*(?:RESIDENCE|ADDRESS))?',
    '_statura':r'STATURA(?:\s*[/|]\s*HEIGHT)?',
    '_atto':r'(?:ESTREMI ATTO DI NASCITA|ATTO DI NASCITA|NOTIZIA)(?:\s*[/|]\s*[^:]+)?',
    '_genitori':r'(?:COGNOME E NOME DEL PADRE E DELLA MADRE|GENITORI)(?:\s*[/|]\s*[^:]+)?',
}

def clean(x): return ' '.join(x.upper().split())

def _label(s):
    for key, pattern in LABELS.items():
        match = re.match(pattern+r'(?=\s|:|$)', clean(s))
        if match:
            tail=clean(s)[match.end():]
            if key in ('nome','cognome') and tail.strip() and '/' not in match.group() and not tail.lstrip().startswith(':'):
                continue
            return key, tail.strip(' :/-')
    return None, ''

def _date(s):
    m=re.search(DATE_RE,s)
    if m:
        try: return date(int(m[3]),int(m[2]),int(m[1])).strftime('%d/%m/%Y')
        except ValueError: pass
    return ''

def _iso(s):
    try:
        d,m,y=map(int,s.split('/'));return date(y,m,d)
    except (ValueError,TypeError):return None

def _name(s):
    return s if s and len(s)<=100 and all(c.isalpha() or c in " -'’" for c in s) else ''

def _candidate(lines, index, tail, multi=False):
    if tail: return tail
    origin=lines[index]
    if not origin.bottom:
        out=[]
        for ln in lines[index+1:index+(4 if multi else 2)]:
            if _label(ln.text)[0] or '<' in ln.text: break
            out.append(clean(ln.text))
        return ' '.join(out)
    h=max(8,origin.bottom-origin.y)
    opts=[]
    for j,ln in enumerate(lines):
        if j==index or ln.y<origin.bottom-h*.3 or ln.y>origin.bottom+5*h:continue
        if not (origin.x-h*2 <= ln.x <= origin.right+h*2):continue
        if ln.x>origin.x+max(h*3,(origin.right-origin.x)*.6):continue
        opts.append((ln.y,abs(ln.x-origin.x),ln))
    out=[]
    for _,__,ln in sorted(opts,key=lambda x:x[:2]):
        if _label(ln.text)[0] or '<' in ln.text:break
        if out and not multi:break
        out.append(clean(ln.text))
        if len(out)==2:break
    return ' '.join(out)

def _labels(lines):
    out={}
    for i,ln in enumerate(lines):
        k,tail=_label(ln.text)
        if k and not k.startswith('_'):
            val=_candidate(lines,i,tail,k in ('residenza_documento','nascita'))
            if val and k not in out:out[k]=val
    return out

def check_digit(s):
    alphabet='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    return str(sum((0 if c=='<' else alphabet.index(c))*[7,3,1][i%3] for i,c in enumerate(s))%10)

def _mrz(lines):
    candidates=[]
    for ln in lines:
        s=re.sub(r'\s','',ln.text.upper()).replace('«','<<').replace('‹','<')
        if re.fullmatch(r'[A-Z0-9<]{30}',s):candidates.append(s)
    for a,b,c in zip(candidates,candidates[1:],candidates[2:]):
        if not a.startswith('C<ITA') and not a.startswith('I<ITA'):continue
        if not re.fullmatch(SERIAL_RE,a[5:14]):continue
        if not (b[:7].isdigit() and b[8:15].isdigit() and b[7] in 'MF<' and b[29].isdigit() and a[14].isdigit()):continue
        try:
            checks=[check_digit(a[5:14])==a[14],check_digit(b[:6])==b[6],check_digit(b[8:14])==b[14],check_digit(a[5:30]+b[:7]+b[8:15]+b[18:29])==b[29]]
        except ValueError:continue
        if not all(checks):continue
        if not re.fullmatch(r'[A-Z<]+',c) or '<<' not in c:continue
        cognome,nome=c.split('<<',1)
        return {'numero_cie':a[5:14],'nascita_yy':b[:6],'scadenza_yy':b[8:14],
                'sesso':b[7].strip('<'),'cittadinanza':b[15:18].strip('<'),
                'cognome':cognome.replace('<',' ').strip(),'nome':nome.replace('<',' ').strip()}
    return None

def _norm_name(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.upper()) if 'A'<=c<='Z')

def _resolve_yy(s,birth):
    today=date.today();result=[]
    for century in (1800,1900,2000,2100):
        try:d=date(century+int(s[:2]),int(s[2:4]),int(s[4:6]))
        except ValueError:continue
        if birth and 0<=(today-d).days<=366*120:result.append(d)
        if not birth and abs((today-d).days)<=366*25:result.append(d)
    return result[0].strftime('%d/%m/%Y') if len(result)==1 else ''

def valid_cf(s):
    if not re.fullmatch(CF_RE,s):return False
    odd=dict(zip('0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ',[1,0,5,7,9,13,15,17,19,21,1,0,5,7,9,13,15,17,19,21,2,4,18,20,11,3,6,8,12,14,16,10,22,25,24,23]))
    even={c:i for i,c in enumerate('ABCDEFGHIJKLMNOPQRSTUVWXYZ')};even.update({str(i):i for i in range(10)})
    return chr(65+sum((odd if i%2==0 else even)[c] for i,c in enumerate(s[:15]))%26)==s[-1]

def _residence(s):
    # Non dedurre mai il comune dal luogo di nascita. Proponi solo testo
    # presente nella residenza OCR, con successiva conferma dell'operatore.
    if not s:return '', ''
    street=r"(?:VIALE|VIA|PIAZZALE|PIAZZA|CORSO|CONTRADA|C\.DA|VICOLO|VICO|STRADA|LARGO|LOCALIT[ÀA]|LOC\.)\s+.+"
    town=r"[A-ZÀÈÉÌÒÙ'’ -]+?(?:\s*\([A-Z]{2}\))?"
    m=re.fullmatch(r'('+town+r')\s*[-,; ]+\s*('+street+r')',s)
    if m and not re.search(r'\b(?:VIA|VIALE|PIAZZA|CONTRADA|CORSO)\b',m[1]):
        return m[1].strip(),m[2].strip()
    # Comune dopo numero civico, con o senza CAP e provincia.
    m=re.fullmatch(r'('+street+r'?)\s*[-,; ]+\s*(?:\d{5}\s+)?('+town+r')',s)
    if m and re.search(r'\d(?:/[A-Z0-9]+|[A-Z])?$',m[1].strip(' ,;-')):
        return m[2].strip(),m[1].strip(' ,;-')
    # Se il testo è soltanto una via, non riempire il comune.
    if re.fullmatch(street,s):return '',s
    if re.fullmatch(town,s) and re.search(r'\([A-Z]{2}\)$',s):return s,''
    return '',''

def parse(front,back):
    """Restituisce dati proposti e avvisi; non conserva immagini né salva dati."""
    front=list(front);back=list(back); f=_labels(front);b=_labels(back)
    out={key:'' for key in FIELDS}; warnings=[]
    for k in ('cognome','nome','comune_rilascio'):
        out[k]=_name(f.get(k,''))
    n=f.get('nascita','');out['data_nascita']=_date(n)
    out['luogo_nascita']=re.sub(DATE_RE,'',n).strip(' ,-/') if out['data_nascita'] else ''
    for k in ('data_emissione','data_scadenza'):out[k]=_date(f.get(k,''))
    out['sesso']=f.get('sesso','') if f.get('sesso') in ('M','F') else ''
    out['cittadinanza']=_name(f.get('cittadinanza',''))
    serials=set(re.findall(SERIAL_RE,' '.join(clean(x.text) for x in front)))
    if len(serials)==1:out['numero_cie']=serials.pop()
    cf=set(re.findall(CF_RE,' '.join(clean(x.text) for x in back)))
    if len(cf)==1:
        v=cf.pop();out['codice_fiscale']=v
        if not valid_cf(v):warnings.append('Codice fiscale: carattere di controllo non valido; verificare.')
    out['residenza_documento']=b.get('residenza_documento','')
    out['comune'],out['indirizzo']=_residence(out['residenza_documento'])
    if out['residenza_documento'] and not (out['comune'] and out['indirizzo']):warnings.append('Residenza: separare o completare comune e indirizzo a mano.')
    mrz=_mrz(back)
    if mrz:
        for k in ('numero_cie','cognome','nome','sesso','cittadinanza'):
            if out[k] and _norm_name(out[k])!=_norm_name(mrz[k]) and k in ('cognome','nome'):
                warnings.append(FIELDS[k]+': fronte e MRZ non coincidono (possibile abbreviazione).')
            elif out[k] and k in ('numero_cie','sesso') and out[k]!=mrz[k]:warnings.append(FIELDS[k]+': fronte e MRZ non coincidono.')
            elif not out[k]:out[k]=mrz[k]
        for k,raw in [('data_nascita','nascita_yy'),('data_scadenza','scadenza_yy')]:
            d=_iso(out[k]); value=mrz[raw]
            if d and d.strftime('%y%m%d')!=value:warnings.append(FIELDS[k]+': fronte e MRZ non coincidono.')
            elif not d:
                out[k]=_resolve_yy(value,k=='data_nascita')
                if not out[k]:warnings.append(FIELDS[k]+': anno ambiguo; completare a mano.')
    else:warnings.append('MRZ non leggibile o checksum non valido: controllare il retro.')
    if _iso(out['data_scadenza']) and _iso(out['data_scadenza'])<date.today():warnings.append('Data di scadenza precedente a oggi.')
    if not all(out[k] for k in ('nome','cognome','numero_cie','data_nascita','data_scadenza')):warnings.append('Alcuni campi principali non sono stati rilevati: completare a mano.')
    return out,warnings,bool(mrz)

def dati_spuntista(d):
    return {k:str(d.get(k,'')).strip() for k in ('nome','cognome','codice_fiscale','comune','indirizzo') if str(d.get(k,'')).strip()}
