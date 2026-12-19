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

DATE_RE = r'(?<!\d)(\d{1,2})\s*[./,\-–·]\s*(\d{1,2})\s*[./,\-–·]\s*(\d{4})(?!\d)|(?<!\d)(\d{1,2})\s+(\d{1,2})\s+(\d{4})(?!\d)'
SERIAL_RE = r'(?<![A-Z0-9])([A-Z]{2}\d{5}[A-Z]{2})(?![A-Z0-9])'
CF_RE = r'(?<![A-Z0-9])([A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z])(?![A-Z0-9])'
# Etichette italiane e inglesi indipendenti: ML Kit può restituire
# una sola riga bilingue, due righe o la traduzione unita al dato.
ITALIAN = {
    'cognome':r'COGNOME',
    'nome':r'NOME',
    'nascita':r'(?:LUOGO\s+E\s+DATA\s+DI\s+NASCITA|LUOGO\s+DI\s+NASCITA|DATA\s+DI\s+NASCITA)',
    'data_emissione':r'(?:DATA\s+DI\s+EMISSIONE|EMISSIONE|RILASCIO)',
    'data_scadenza':r'(?:DATA\s+DI\s+SCADENZA|SCADENZA)',
    'comune_rilascio':r'(?:COMUNE DI RILASCIO|COMUNE DI|COMUNE|MUNICIPALIT[ÀA])',
    'sesso':r'SESSO',
    'cittadinanza':r'CITTADINANZA',
    'codice_fiscale':r'CODICE FISCALE',
    'residenza_documento':r'(?:INDIRIZZO\s+DI\s+RESIDENZA|RESIDENZA)',
    '_statura':r'STATURA',
    '_atto':r'(?:ESTREMI\s+(?:DELL[’\']?\s*)?ATTO DI NASCITA|ATTO DI NASCITA|NOTIZIA)',
    '_genitori':r'(?:COGNOME E NOME DEL PADRE E DELLA MADRE|GENITORI)',
    '_firma':r'FIRMA',
    '_can':r'(?:CAN|CARD ACCESS NUMBER)',
}
ENGLISH = {
    'cognome':r'SURNAME',
    'nome':r'(?:GIVEN NAMES?|NAME)',
    'nascita':r'(?:PLACE\s+AND\s+DATE\s+OF\s+BIRTH|PLACE\s+OF\s+BIRTH|DATE\s+OF\s+BIRTH)',
    'data_emissione':r'(?:ISSUING DATE|DATE OF ISSUE|ISSUE DATE|ISSUING|ISSUE)',
    'data_scadenza':r'(?:DATE OF EXPIRY|EXPIRY DATE|EXPIRATION DATE|EXPIRY)',
    'comune_rilascio':r'(?:MUNICIPALITY|ISSUING AUTHORITY)',
    'sesso':r'SEX',
    'cittadinanza':r'NATIONALITY',
    'codice_fiscale':r'(?:FISCAL CODE|TAX CODE)',
    'residenza_documento':r'(?:RESIDENCE ADDRESS|ADDRESS OF RESIDENCE|RESIDENCE|ADDRESS)',
    '_statura':r'HEIGHT',
    '_atto':r'(?:BIRTH CERTIFICATE|BIRTH RECORD)',
    '_genitori':r'(?:PARENTS|FATHER AND MOTHER)',
    '_firma':r'SIGNATURE',
}
LABELS = {k: v for k,v in ITALIAN.items()}

def clean(x): return ' '.join(x.upper().split())

def _label(s):
    s=clean(s).lstrip('/|\\ ')
    # Prima le etichette più lunghe, evitando che un prefisso corto
    # (COMUNE, NOME) intercetti un'altra etichetta.
    for key in sorted(ITALIAN,key=lambda k: -len(ITALIAN[k])):
        it=ITALIAN[key]; en=ENGLISH.get(key)
        boundary=r'(?=\s|[:/|\\]|$)'
        both=re.match(it+r'(?:\s*[/|\\]\s*|\s+)'+en+boundary,s) if en else None
        match=both or re.match(it+boundary,s)
        if match:
            tail=s[match.end():]
            if key in ('nome','cognome') and not both and tail.strip(' /|\\') and not tail.lstrip().startswith(':'):
                continue
            return key,tail.strip(' :/|\\-')
    for key in sorted(ENGLISH,key=lambda k:-len(ENGLISH[k])):
        match=re.match(ENGLISH[key]+r'(?=\s|[:/|\\]|$)',s)
        if match:
            return key,s[match.end():].strip(' :/|\\-')
    return None,''

def _date(s):
    for m in re.finditer(DATE_RE,s):
        d,mo,y=m.groups()[:3] if m[1] else m.groups()[3:]
        try: return date(int(y),int(mo),int(d)).strftime('%d/%m/%Y')
        except ValueError: continue
    return ''

def _iso(s):
    try:
        d,m,y=map(int,s.split('/'));return date(y,m,d)
    except (ValueError,TypeError):return None

def _name(s):
    return s if s and len(s)<=100 and all(c.isalpha() or c in " -'’" for c in s) else ''

def _geometry(ln):
    return ln.right>ln.x and ln.bottom>ln.y

def _near(origin, ln, key):
    """Associa le righe per sovrapposizione e allineamento, non per indice."""
    h=max(8,origin.bottom-origin.y)
    lh=max(8,ln.bottom-ln.y)
    if ln.y < origin.bottom-max(h,lh)*.35:
        return False
    if ln.y-origin.bottom > max(h,lh)*(9 if key=='residenza_documento' else 6):
        return False
    overlap=min(origin.right,ln.right)-max(origin.x,ln.x)
    # Sul retro l'indirizzo può essere molto più largo dell'etichetta,
    # oppure iniziare a sinistra della stessa.
    if key=='residenza_documento':
        return overlap>=-2*max(h,lh) or abs(origin.x-ln.x)<=4*max(h,lh)
    return (abs(origin.x-ln.x)<=3*max(h,lh) or
            overlap>=.35*min(origin.right-origin.x,ln.right-ln.x))

def _mrz_like(text):
    return '<' in text or '«' in text or bool(re.fullmatch(r'[A-Z0-9]{30}',text))

def _looks_value(key, text):
    if not text or _mrz_like(text):return False
    if key in ('data_emissione','data_scadenza'):return bool(_date(text))
    if key=='sesso':return text in ('M','F')
    if key=='cittadinanza':return bool(re.fullmatch(r'[A-Z]{3}',text))
    if key in ('nome','cognome','comune_rilascio'):return bool(_name(text))
    if key=='codice_fiscale':return bool(re.search(CF_RE,text))
    if key=='residenza_documento':
        return not (re.fullmatch(CF_RE,text) or re.fullmatch(SERIAL_RE,text) or _date(text))
    return True

def _candidate(lines,index,tail,key):
    origin=lines[index]
    multi=key in ('residenza_documento','nascita')
    out=[]
    geom=_geometry(origin)
    if geom:
        # Esclude le righe appartenenti a una diversa colonna o a
        # un'altra etichetta più vicina sulla stessa fascia verticale.
        opts=[]
        for j,ln in enumerate(lines):
            if j==index or not _geometry(ln) or not _near(origin,ln,key):continue
            competing=False
            for other in lines:
                k,_=_label(other.text)
                if not k or k==key or not _geometry(other):continue
                if other.y < origin.y-max(8,origin.bottom-origin.y):continue
                if other.y>=ln.y or not _near(other,ln,k):continue
                if abs(other.x-ln.x)+max(8,other.bottom-other.y)*.5 < abs(origin.x-ln.x):
                    competing=True;break
            if not competing:opts.append(ln)
        opts.sort(key=lambda ln:(ln.y,ln.x))
    else:
        opts=lines[index+1:index+(9 if multi else 5)]
    # Il dato può essere sulla stessa riga della label.
    if tail:
        if _looks_value(key,tail):
            out.append(tail)
            if not multi:return tail
        else:
            # Una traduzione non è mai un valore anagrafico.
            k,_=_label(tail)
            if k!=key:return ''
    for ln in opts:
        text=clean(ln.text)
        if not text:continue
        k,rest=_label(text)
        if k:
            if k!=key:break
            # Seconda riga inglese: saltala, oppure usa il solo dato
            # eventualmente presente dopo la traduzione.
            if not rest:continue
            text=rest
        if _mrz_like(text):break
        if not _looks_value(key,text):
            # Non cercare una data o un valore in campi successivi.
            break
        if not multi:return text
        if out and key=='nascita' and _date(' '.join(out)) and re.sub(DATE_RE,'',' '.join(out)).strip(' ,-/'):
            break
        if text not in out:out.append(text)
        if len(out)>=(4 if key=='residenza_documento' else 3):break
    return ' '.join(out)

def _date_affiancate(lines):
    # ML Kit può fondere le due etichette (e le rispettive date)
    # in un'unica riga OCR. Associa per ordine SOLO se ci sono
    # esattamente due date valide e due etichette distinte.
    out={}
    pattern=re.compile(r'(?<![A-Z])(?:EMISSIONE|SCADENZA)(?![A-Z])')
    for i,ln in enumerate(lines):
        txt=clean(ln.text)
        labels=list(pattern.finditer(txt))
        if len(labels)!=2 or labels[0][0]==labels[1][0]:continue
        keys=['data_emissione' if m[0]=='EMISSIONE' else 'data_scadenza' for m in labels]
        values=[_date(m[0]) for m in re.finditer(DATE_RE,txt)]
        if not values and i+1<len(lines):
            nxt=lines[i+1];row=clean(nxt.text)
            if _label(row)[0] or _mrz_like(row):continue
            if _geometry(ln) and _geometry(nxt) and not _near(ln,nxt,'data_emissione'):continue
            if re.sub(DATE_RE,'',row).strip(' ,;|-'):continue
            values=[_date(m[0]) for m in re.finditer(DATE_RE,row)]
        if len(values)==2 and all(values):
            out.update(zip(keys,values))
    return out

def _labels(lines):
    out={}
    for i,ln in enumerate(lines):
        k,tail=_label(ln.text)
        if k in ('data_emissione','data_scadenza') and re.search(r'\b(?:EMISSIONE|SCADENZA)\b',tail):continue
        if k and not k.startswith('_'):
            val=_candidate(lines,i,tail,k)
            if not val:continue
            # Le etichette separate possono produrre una seconda lettura
            # parziale; conserva quella che contiene più informazione.
            if k not in out:out[k]=val
            elif k in ('nascita','residenza_documento') and len(val)>len(out[k]) and out[k] in val:
                out[k]=val
    for k,v in _date_affiancate(lines).items():
        out.setdefault(k,v)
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
    m=re.fullmatch(r'(?:\d{5}\s+)?('+town+r')\s*[-,; ]+\s*('+street+r')',s)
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

def _residenza_senza_label(lines):
    # Fallback prudenziale sul SOLO retro: una riga di indirizzo
    # riconoscibile e un comune adiacente con provincia esplicita.
    # Non ricavare mai la residenza da altri dati anagrafici.
    hits=[]
    for i,ln in enumerate(lines):
        text=clean(ln.text)
        if _label(text)[0] or _mrz_like(text):continue
        town,street=_residence(text)
        if not street or not re.search(r'\d',street):continue
        candidate=text
        if not town:
            for j in (i-1,i+1):
                if not 0<=j<len(lines):continue
                neighbor=lines[j];t=clean(neighbor.text)
                if _label(t)[0] or not re.fullmatch(r'(?:\d{5}\s+)?[A-ZÀÈÉÌÒÙ\'’ -]+\s*\([A-Z]{2}\)',t):continue
                if _geometry(ln) and _geometry(neighbor):
                    if abs(ln.y-neighbor.y)>4*max(8,ln.bottom-ln.y,neighbor.bottom-neighbor.y):continue
                    if min(ln.right,neighbor.right)<max(ln.x,neighbor.x):continue
                candidate=(t+' '+text) if j<i else (text+' '+t)
                break
        hits.append(candidate)
    return hits[0] if len(set(hits))==1 else ''

def parse(front,back):
    """Restituisce dati proposti e avvisi; non conserva immagini né salva dati."""
    front=list(front);back=list(back); f=_labels(front);b=_labels(back)
    out={key:'' for key in FIELDS}; warnings=[]
    for k in ('cognome','nome','comune_rilascio'):
        out[k]=_name(f.get(k,''))
    n=f.get('nascita','');out['data_nascita']=_date(n)
    out['luogo_nascita']=re.sub(DATE_RE,'',n).strip(' ,-/')
    for k in ('data_emissione','data_scadenza'):out[k]=_date(f.get(k,''))
    out['sesso']=f.get('sesso','') if f.get('sesso') in ('M','F') else ''
    out['cittadinanza']=f.get('cittadinanza','') if re.fullmatch(r'[A-Z]{3}',f.get('cittadinanza','')) else ''
    serials=set(re.findall(SERIAL_RE,' '.join(clean(x.text) for x in front)))
    if len(serials)==1:out['numero_cie']=serials.pop()
    cf=set(re.findall(CF_RE,' '.join(clean(x.text) for x in back)))
    if len(cf)==1:
        v=cf.pop();out['codice_fiscale']=v
        if not valid_cf(v):warnings.append('Codice fiscale: carattere di controllo non valido; verificare.')
    out['residenza_documento']=b.get('residenza_documento','')
    if not out['residenza_documento']:
        out['residenza_documento']=_residenza_senza_label(back)
        if out['residenza_documento']:
            warnings.append('Residenza individuata senza etichetta certa: verificare sul retro.')
    out['comune'],out['indirizzo']=_residence(out['residenza_documento'])
    if out['residenza_documento'] and not (out['comune'] and out['indirizzo']):warnings.append('Residenza: separare o completare comune e indirizzo a mano.')
    if back and not out['residenza_documento']:warnings.append('Residenza non rilevata: verificare il retro e inserire manualmente.')
    mrz=_mrz(back)
    if mrz:
        for k in ('numero_cie','cognome','nome','sesso','cittadinanza'):
            if out[k] and _norm_name(out[k])!=_norm_name(mrz[k]) and k in ('cognome','nome'):
                warnings.append(FIELDS[k]+': fronte e MRZ non coincidono (possibile abbreviazione).')
            elif out[k] and k in ('numero_cie','sesso','cittadinanza') and out[k]!=mrz[k]:warnings.append(FIELDS[k]+': fronte e MRZ non coincidono.')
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
