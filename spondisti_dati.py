"""Contratto condiviso, senza dipendenze esterne."""
from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

TIPI = ('anagrafiche', 'presenze', 'versamenti')
def vuoto(): return {k: [] for k in TIPI}
def id_nuovo(): return str(uuid4())
def giorno(v): return date.fromisoformat(v).isoformat()
def numero(v, facoltativo=False):
    if facoltativo and (v is None or v == ''): return None
    try: n=Decimal(str(v).replace(',', '.'))
    except InvalidOperation: raise ValueError('Importo o superficie non valido.')
    if not n.is_finite() or n<0 or n>Decimal('99999999.99') or n!=n.quantize(Decimal('.01')): raise ValueError('Valore numerico non valido (massimo due decimali).')
    return format(n, '.2f')
def normalizza(tipo, r):
    def txt(k, maxlen=300):
        v=r.get(k,'')
        if not isinstance(v,str) or len(v)>maxlen: raise ValueError('Campo non valido: '+k)
        return v.strip()
    def uid(k): return str(UUID(r[k]))
    def data(k, optional=False): return None if optional and not r.get(k) else giorno(r[k])
    d={'id':uid('id'),'note':txt('note',4000)}
    if tipo=='anagrafiche':
        d.update({k:txt(k,lim) for k,lim in [('nome',100),('cognome',100),('partita_iva',30),('codice_fiscale',30),('comune',150),('indirizzo',300)]})
        if not d['nome'] or not d['cognome']: raise ValueError('Nome e cognome obbligatori.')
    elif tipo=='presenze':
        d.update(spondista_id=uid('spondista_id'),giornata_id=int(r['giornata_id']),data=data('data'),posizione=txt('posizione'),superficie=numero(r.get('superficie'),True),importo_dovuto=numero(r['importo_dovuto']),data_consegna=data('data_consegna',True))
        if d['giornata_id']<=0: raise ValueError('Giornata non valida.')
    elif tipo=='versamenti':
        d.update(presenza_id=uid('presenza_id'),data_versamento=data('data_versamento'),data_esibizione=data('data_esibizione'),importo=numero(r['importo']),estremi=txt('estremi'))
        if Decimal(d['importo'])<=0: raise ValueError('Importo versato deve essere positivo.')
    else: raise ValueError('Tipo sconosciuto.')
    return d

def valida(archivio):
    if not isinstance(archivio,dict) or set(archivio)!=set(TIPI): raise ValueError('Archivio spuntisti non valido.')
    out=vuoto()
    for k in TIPI:
        if not isinstance(archivio[k],list): raise ValueError('Elenco non valido.')
        out[k]=[normalizza(k,r) for r in archivio[k]]
        if len({r['id'] for r in out[k]})!=len(out[k]): raise ValueError('ID duplicati.')
    return out

def unisci(base, delta):
    return {k:list({r['id']:r for r in base[k]+delta[k]}.values()) for k in TIPI}
def stato(p, versamenti):
    totale=sum((Decimal(v['importo']) for v in versamenti if v['presenza_id']==p['id']),Decimal(0))
    dovuto=Decimal(p['importo_dovuto'])
    s='Versamento esibito' if totale>0 and totale>=dovuto else 'Versamento parziale' if totale else 'Consegnato' if p['data_consegna'] else 'Da consegnare'
    return s,totale,max(Decimal(0),dovuto-totale)


def valida_delta(delta):
    if not isinstance(delta, dict): raise ValueError('Modifiche non valide.')
    out=valida({k:v for k,v in delta.items() if k!='eliminazioni'})
    raw=delta.get('eliminazioni', {})
    if not isinstance(raw,dict) or set(raw)-{'presenze','versamenti'}: raise ValueError('Eliminazioni non valide.')
    out['eliminazioni']={}
    for k in ('presenze','versamenti'):
        ids=raw.get(k,[])
        if not isinstance(ids,list): raise ValueError('Eliminazioni non valide.')
        ids=[str(UUID(i)) for i in ids]
        if set(ids)&{r['id'] for r in out[k]}: raise ValueError('Salvataggio ed eliminazione dello stesso record.')
        out['eliminazioni'][k]=list(dict.fromkeys(ids))
    return out

def applica_delta(base,delta):
    d=valida_delta(delta)
    out=unisci(base,d)
    for k,ids in d['eliminazioni'].items():
        out[k]=[r for r in out[k] if r['id'] not in ids]
    return out

def filtra(archive, ricerca='', anno=''):
    anno=str(anno or '').strip()
    if anno and (len(anno)!=4 or not anno.isascii() or not anno.isdigit() or int(anno)==0):
        raise ValueError('Indicare un anno di quattro cifre oppure lasciare vuoto.')
    q=ricerca.casefold().split()
    result=[]
    for a in sorted(archive['anagrafiche'],key=lambda x:(x['cognome'].casefold(),x['nome'].casefold())):
        if not all(t in ' '.join(a[k] for k in ('cognome','nome','partita_iva','codice_fiscale')).casefold() for t in q): continue
        ps=[p for p in archive['presenze'] if p['spondista_id']==a['id'] and (not anno or p['data'][:4]==anno)]
        if anno and not ps: continue
        result.append(dict(a,presenze_totali=len(ps),presenze_pagate=sum(stato(p,archive['versamenti'])[0]=='Versamento esibito' for p in ps)))
    return result
