"""Verifica formale offline di identificativi fiscali italiani e similitudine."""
from datetime import date
from difflib import SequenceMatcher
from unicodedata import normalize, combining
import re

OMOCODIA = str.maketrans('LMNPQRSTUV','0123456789')
MESI = 'ABCDEHLMPRST'
DISPARI = dict(zip('0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ',
    [1,0,5,7,9,13,15,17,19,21,1,0,5,7,9,13,15,17,19,21,2,4,18,20,11,3,6,8,12,14,16,10,22,25,24,23]))

def normalizza_fiscale(value):
    """Le spaziature accidentali sono rimosse; prefisso IT ammesso per P. IVA."""
    raw = ''.join((value or '').upper().split())
    if re.fullmatch(r'IT[0-9]{11}', raw):
        raw = raw[2:]
    return raw

def verifica_fiscale(value):
    """Restituisce (categoria, messaggio errore); formato e checksum, non anagrafe."""
    v=normalizza_fiscale(value)
    if not v: return ('',None)
    if re.fullmatch(r'[0-9]{11}',v):
        digits=[int(c) for c in v]
        total=sum(n if i%2==0 else (2*n if n<5 else 2*n-9) for i,n in enumerate(digits[:10]))
        if v=='00000000000' or (10-total%10)%10!=digits[-1]:
            return ('P. IVA / C.F. numerico','Cifra di controllo dell’identificativo numerico non valida.')
        return ('P. IVA / C.F. numerico',None)
    if not re.fullmatch(r'[A-Z]{6}[0-9LMNPQRSTUV]{2}[ABCDEHLMPRST][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]', v):
        return ('','Usare 11 cifre (P. IVA o C.F. numerico) oppure un C.F. personale di 16 caratteri.')
    year=int(v[6:8].translate(OMOCODIA))
    month=MESI.index(v[8])+1
    day=int(v[9:11].translate(OMOCODIA))
    if day>40: day-=40
    try: date(2000+year,month,day)
    except ValueError: return ('C.F. personale','Data codificata nel C.F. non valida.')
    total=sum(DISPARI[c] if i%2==0 else int(c) if c.isdigit() else ord(c)-65 for i,c in enumerate(v[:15]))
    if chr(65+total%26)!=v[-1]:
        return ('C.F. personale','Carattere di controllo del codice fiscale non valido.')
    return ('C.F. personale',None)

def _parole(value):
    value=''.join(c for c in normalize('NFKD',value or '').casefold() if not combining(c))
    return re.findall(r'[^\W_]+',value,flags=re.UNICODE)

def similarita(a,b,azienda=False):
    """Punteggio euristico; non determina l'identità giuridica."""
    def clean(x):
        p=_parole(x)
        if azienda:
            # Togli solo forme societarie finali note, anche se punteggiate.
            suffixes=[('s','r','l'),('s','n','c'),('s','a','s'),('s','p','a'),('srls',),('srl',),('snc',),('sas',),('spa',)]
            for suffix in suffixes:
                if len(p)>len(suffix) and tuple(p[-len(suffix):])==suffix:
                    p=p[:-len(suffix)]
                    break
        return p
    x,y=clean(a),clean(b)
    if not x or not y: return 0
    if x==y or sorted(x)==sorted(y): return 1
    l,r=' '.join(x),' '.join(y)
    if min(len(l),len(r))<5: return 0
    return max(SequenceMatcher(None,l,r,autojunk=False).ratio(),
        SequenceMatcher(None,' '.join(sorted(x)),' '.join(sorted(y)),autojunk=False).ratio())
