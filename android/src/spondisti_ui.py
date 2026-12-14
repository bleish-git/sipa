"""Pannello condiviso Desktop/Android. I callback persistono prima del refresh."""
import flet as ft
from datetime import date
from spondisti_dati import id_nuovo, normalizza, vuoto, stato
from scambio_presenze import interpreta_data, data_visibile

def pannello(page, carica, salva, contesto=None, luoghi=None, scrivibile=True, giornate=None):
    luoghi=luoghi or {}; giornate=giornate or []
    root=ft.Column(spacing=8); query=ft.TextField(label='Cerca nome, cognome, P.IVA, CF'); solo=ft.Checkbox(label='Solo presenti nella rilevazione',value=bool(contesto),visible=bool(contesto)); lista=ft.Column(spacing=6)
    errore=ft.Text(color=ft.Colors.RED_700)
    def campo(label,value='',**kw): return ft.TextField(label=label,value=str(value if value is not None else ''),**kw)
    def data(label,value=None): return campo(label+' (GG/MM/AAAA)',data_visibile(value) if value else '')
    def iso(f): return interpreta_data(f.value).isoformat() if f.value.strip() else None
    def commit(k,r):
        d=vuoto();d[k]=[normalizza(k,r)];salva(d)
    def form(titolo,controls,azione,after):
        err=ft.Text(color=ft.Colors.RED_700)
        def ok(e):
            try: azione();page.pop_dialog();after()
            except Exception as exc: err.value=str(exc);page.update()
        page.show_dialog(ft.AlertDialog(modal=True,title=ft.Text(titolo),content=ft.Container(width=520,height=min(540,max(280,(page.height or 650)-210)),content=ft.Column(controls+[err],scroll=ft.ScrollMode.AUTO)),actions=[ft.TextButton('Annulla',on_click=lambda e:page.pop_dialog()),ft.Button('Salva',on_click=ok)]))
    def anagrafica(r=None):
        r=r or {'id':id_nuovo()}; fields={k:campo(label,r.get(k,'')) for k,label in [('cognome','Cognome *'),('nome','Nome *'),('partita_iva','Partita IVA'),('codice_fiscale','Codice fiscale'),('comune','Comune di residenza'),('indirizzo','Indirizzo e civico'),('note','Note')]}
        def done(): commit('anagrafiche',dict(r,**{k:f.value for k,f in fields.items()}))
        form('Anagrafica spondista',list(fields.values()),done,lambda:scheda(r))
    def presenza(a,p=None):
        nuovo=p is None
        p=p or {'id':id_nuovo(),'spondista_id':a['id'],'giornata_id':contesto['giornata_id'] if contesto else (giornate[0][0] if giornate else 0),'data':interpreta_data(contesto['data']).isoformat() if contesto else date.today().isoformat(),'importo_dovuto':'24.00'}
        day=data('Data presenza',p['data']); day.disabled=not nuovo or bool(contesto)
        gd=ft.Dropdown(label='Giornata mercato',options=[ft.dropdown.Option(key=str(i),text=n) for i,n in giornate],value=str(p['giornata_id']),visible=nuovo and not contesto)
        pos=campo('Posizione (facoltativa)',p.get('posizione')); sup=campo('Superficie m² (facoltativa)',p.get('superficie')); imp=campo('Importo dovuto (€)',p['importo_dovuto']); note=campo('Note',p.get('note'))
        consegna=ft.Checkbox(label='Prestampato consegnato',value=bool(p.get('data_consegna'))); dc=data('Data consegna',p.get('data_consegna') or p['data']);dc.visible=consegna.value
        def toggle(e): dc.visible=consegna.value;page.update()
        consegna.on_change=toggle
        def done():
            r=dict(p,data=iso(day),giornata_id=int(gd.value) if gd.visible else p['giornata_id'],posizione=pos.value,superficie=sup.value,importo_dovuto=imp.value,note=note.value,data_consegna=iso(dc) if consegna.value else None)
            if consegna.value and not r['data_consegna']: raise ValueError('Indicare data consegna.')
            if any(x['id']!=r['id'] and all(x[k]==r[k] for k in ('spondista_id','giornata_id','data')) for x in carica()['presenze']): raise ValueError('Presenza già registrata.')
            commit('presenze',r)
        form('Presenza – '+a['cognome'],[day,gd,pos,sup,imp,consegna,dc,note],done,lambda:scheda(a))
    def versamento(a,p,v=None):
        _,_,res=stato(p,carica()['versamenti']);v=v or {'id':id_nuovo(),'presenza_id':p['id'],'importo':str(res or p['importo_dovuto'])}
        dv=data('Data effettiva versamento',v.get('data_versamento') or date.today().isoformat());de=data('Data esibizione',v.get('data_esibizione') or date.today().isoformat());imp=campo('Importo versato (€)',v['importo']);est=campo('Estremi ricevuta (facoltativi)',v.get('estremi'));note=campo('Note',v.get('note'))
        form('Versamento esibito',[dv,de,imp,est,note],lambda:commit('versamenti',dict(v,data_versamento=iso(dv),data_esibizione=iso(de),importo=imp.value,estremi=est.value,note=note.value)),lambda:scheda(a))
    def scheda(a):
        archive=carica(); a=next(x for x in archive['anagrafiche'] if x['id']==a['id']); ps=sorted([p for p in archive['presenze'] if p['spondista_id']==a['id']],key=lambda p:p['data'],reverse=True)
        controls=[ft.TextButton('← Archivio spondisti',on_click=lambda e:refresh()),ft.Text(a['cognome']+' '+a['nome'],size=20,weight=ft.FontWeight.BOLD),ft.Text(' · '.join(filter(None,[a['partita_iva'],a['codice_fiscale'],a['comune'],a['indirizzo'],a['note']])))]
        if scrivibile:
            controls.append(ft.TextButton('Modifica anagrafica',on_click=lambda e:anagrafica(a)))
            current=next((p for p in ps if contesto and p['giornata_id']==contesto['giornata_id'] and p['data']==interpreta_data(contesto['data']).isoformat()),None)
            if not current: controls.append(ft.Button('Registra presenza',on_click=lambda e:presenza(a)))
        for p in ps:
            status,total,res=stato(p,archive['versamenti']); luogo=luoghi.get(str(p['giornata_id']),str(p['giornata_id']))
            items=[ft.Text(f"{data_visibile(p['data'])} – {luogo}",weight=ft.FontWeight.BOLD),ft.Text(f'{status} · Dovuto € {p["importo_dovuto"]} · Documentato € {total} · Residuo € {res}'),ft.Text('Consegna: '+(data_visibile(p['data_consegna']) if p['data_consegna'] else '—'))]
            if scrivibile: items.extend([ft.TextButton('Modifica presenza / consegna',on_click=lambda e,p=p:presenza(a,p)),ft.TextButton('Registra versamento',on_click=lambda e,p=p:versamento(a,p))])
            for v in archive['versamenti']:
                if v['presenza_id']==p['id']:
                    items.append(ft.Text(f"€ {v['importo']} · versato {data_visibile(v['data_versamento'])} · esibito {data_visibile(v['data_esibizione'])} · {v['estremi']}"))
                    if scrivibile: items.append(ft.TextButton('Modifica versamento',on_click=lambda e,p=p,v=v:versamento(a,p,v)))
            controls.append(ft.Container(content=ft.Column(items),padding=10,bgcolor=ft.Colors.BLUE_GREY_50,border_radius=8))
        root.controls=controls;page.update()
    def refresh(e=None,update=True):
        root.controls=[query,solo]+([ft.Button('Nuovo spondista',on_click=lambda e:anagrafica())] if scrivibile else [])+[errore,lista]
        try:
            archive=carica();q=(query.value or '').casefold().strip();lista.controls=[];errore.value=''
            for a in sorted(archive['anagrafiche'],key=lambda x:(x['cognome'].casefold(),x['nome'].casefold())):
                if q and not all(t in ' '.join(a[k] for k in ('cognome','nome','partita_iva','codice_fiscale')).casefold() for t in q.split()):continue
                current=next((p for p in archive['presenze'] if contesto and p['spondista_id']==a['id'] and p['giornata_id']==contesto['giornata_id'] and p['data']==interpreta_data(contesto['data']).isoformat()),None)
                if solo.value and not current:continue
                label=a['cognome']+' '+a['nome']+(' · '+stato(current,archive['versamenti'])[0] if current else '')
                lista.controls.append(ft.TextButton(label,on_click=lambda e,a=a:scheda(a)))
            if not lista.controls:lista.controls.append(ft.Text('Nessuno spondista corrispondente.'))
        except Exception as exc:errore.value=str(exc)
        if update:page.update()
    query.on_change=refresh;solo.on_change=refresh;refresh(update=False);return root
