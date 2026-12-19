"""Pannello spuntisti Android; mantiene il contratto di scambio SIPA."""
import asyncio
import stampa_escpos as esc
from stampa_ui import dialog_stampante, autorizza_bluetooth
import flet as ft
from datetime import date
from spondisti_dati import id_nuovo, normalizza, vuoto, stato, filtra
from scambio_presenze import interpreta_data, data_visibile

def _note_con_cie(note, dati):
    """Integra solo gli estremi confermati; non sovrascrive le note manuali."""
    original = note or ''
    labels = (
        ('numero_cie', 'Numero CIE'),
        ('comune_rilascio', 'Comune di emissione'),
        ('data_emissione', 'Data di emissione'),
    )
    righe = []
    for key, label in labels:
        # Non inserire campi vuoti né consentire che un valore OCR
        # multilinea venga interpretato come una nuova annotazione.
        value = ' '.join(str(dati.get(key) or '').split())
        if not value:
            continue
        prefisso = label + ':'
        existing = [line.strip()[len(prefisso):].strip()
                    for line in original.splitlines()
                    if line.strip().casefold().startswith(prefisso.casefold())]
        if existing:
            if any(v.casefold() != value.casefold() for v in existing):
                return original, 'Estremi CIE discordanti nelle Note: verificare e modificare manualmente.'
            continue
        righe.append(f'{label}: {value}')
    if not righe:
        return original, ''
    # Separare gli estremi CIE dal testo libero senza modificarlo.
    updated = (original + ('\n\n' if original and not original.endswith('\n') else '\n' if original else '') +
               '\n'.join(righe))
    if len(updated) > 4000:
        return original, 'Spazio insufficiente nelle Note per gli estremi CIE: completare manualmente.'
    return updated, ''

def pannello(page, carica, salva, contesto=None, luoghi=None, scrivibile=True, giornate=None, elimina=None, report=None, giorni=None, printer=None, permission=None):
    luoghi=luoghi or {}; giornate=giornate or []; giorni=giorni or {}
    if contesto and not giornate: giornate=[(int(i),n) for i,n in luoghi.items()]
    root=ft.Column(spacing=8); query=ft.TextField(label='Cerca nome, cognome, P.IVA, CF'); solo=ft.Checkbox(label='Solo presenti nella rilevazione',value=False,visible=bool(contesto)); lista=ft.Column(spacing=6)
    anno=ft.TextField(label="Anno (vuoto = tutti)",max_length=4,keyboard_type=ft.KeyboardType.NUMBER)
    errore=ft.Text(color=ft.Colors.RED_700)
    def campo(label,value='',**kw): return ft.TextField(label=label,value=str(value if value is not None else ''),**kw)
    def data(label,value=None): return campo(label+' (GG/MM/AAAA)',data_visibile(value) if value else '')
    def iso(f): return interpreta_data(f.value).isoformat() if f.value.strip() else None
    def commit(k,r):
        d=vuoto();d[k]=[normalizza(k,r)];salva(d)
    def form(titolo,controls,azione,after,on_delete=None):
        err=ft.Text(color=ft.Colors.RED_700)
        def ok(e):
            try: azione();page.pop_dialog();after()
            except Exception as exc: err.value=str(exc);page.update()
        page.show_dialog(ft.AlertDialog(modal=True,title=ft.Text(titolo),content=ft.Container(width=520,height=min(540,max(280,(page.height or 650)-210)),content=ft.Column(controls+[err],scroll=ft.ScrollMode.AUTO)),actions=([ft.TextButton('Elimina',on_click=lambda e:(page.pop_dialog(),on_delete()))] if on_delete else [])+[ft.TextButton('Annulla',on_click=lambda e:page.pop_dialog()),ft.Button('Salva',on_click=ok)]))
    def anagrafica(r=None):
        nuovo=r is None
        r=r or {'id':id_nuovo()}; fields={k:campo(label,r.get(k,'')) for k,label in [('cognome','Cognome *'),('nome','Nome *'),('partita_iva','Partita IVA'),('codice_fiscale','Codice fiscale'),('comune','Comune di residenza'),('indirizzo','Indirizzo e civico')]}
        fields['note']=campo('Note',r.get('note',''),multiline=True,min_lines=5,max_lines=10,max_length=4000)
        avviso=ft.Text(size=12,color=ft.Colors.ORANGE_900)
        def importa_cie(dati):
            from cie_parser import dati_spuntista
            dati_anagrafici=dati_spuntista(dati)
            identita_discordante=False
            # Campo già compilato manualmente: non sovrascriverlo.
            skipped=[]
            for k,v in dati_anagrafici.items():
                if not (fields[k].value or '').strip():fields[k].value=v
                elif fields[k].value.strip().casefold()!=v.casefold():
                    skipped.append(fields[k].label)
                    if k in ('nome','cognome','codice_fiscale'):identita_discordante=True
            avviso.value='Dati proposti: verifica e completa prima di salvare.'
            if skipped:avviso.value+=' Campi già compilati non modificati: '+', '.join(skipped)+'.'
            if identita_discordante:
                avviso.value+=' Estremi CIE non aggiunti: verificare i dati identificativi discordanti.'
            else:
                fields['note'].value, nota_avviso = _note_con_cie(fields['note'].value, dati)
                if nota_avviso:avviso.value+=' '+nota_avviso
            cf=(fields['codice_fiscale'].value or '').strip().upper()
            if cf and any(a['id']!=r['id'] and a['codice_fiscale'].strip().upper()==cf for a in carica()['anagrafiche']):
                avviso.value+=' Attenzione: codice fiscale già presente nell’archivio locale.'
            page.update()
        async def scan(e):
            from cie_ui import acquisisci_cie
            await acquisisci_cie(page,permission,importa_cie)
        def done(): commit('anagrafiche',dict(r,**{k:f.value for k,f in fields.items()}))
        controls=([ft.OutlinedButton('Acquisisci da CIE',icon=ft.Icons.CAMERA_ALT,on_click=scan),avviso] if nuovo else [])
        if printer is not None and not printer.address:
            # Richiesta nel contesto dell'anagrafica, non all'apertura della rilevazione.
            prompt=ft.Text('Nessuna stampante configurata. Puoi associarla ora oppure continuare senza.')
            def aggiorna_stampante():
                prompt.value=('Stampante salvata: '+printer.name if printer.address else
                              'Nessuna stampante configurata. Puoi continuare senza.')
                associa.visible=not bool(printer.address)
                page.update()
            associa=ft.OutlinedButton('Configura stampante Bluetooth',icon=ft.Icons.PRINT,
                on_click=lambda e:dialog_stampante(page,printer,permission,aggiorna_stampante))
            controls=[prompt,associa]+controls
        form('Anagrafica spuntista',controls+list(fields.values()),done,lambda:scheda(r))
    def presenza(a,p=None):
        nuovo=p is None
        p=p or {'id':id_nuovo(),'spondista_id':a['id'],'giornata_id':contesto['giornata_id'] if contesto else (giornate[0][0] if giornate else 0),'data':interpreta_data(contesto['data']).isoformat() if contesto else date.today().isoformat(),'importo_dovuto':'24.00'}
        day=data('Data presenza',p['data']); day.disabled=nuovo and bool(contesto)
        gd=ft.Dropdown(label='Giornata mercato',options=[ft.dropdown.Option(key=str(i),text=n) for i,n in giornate],value=str(p['giornata_id']),visible=not (nuovo and contesto))
        pos=campo('Posizione (facoltativa)',p.get('posizione')); sup=campo('Superficie m² (facoltativa)',p.get('superficie')); imp=campo('Importo dovuto (€)',p['importo_dovuto']); note=campo('Note',p.get('note'))
        consegna=ft.Checkbox(label='Prestampato consegnato',value=bool(p.get('data_consegna'))); dc=data('Data consegna',p.get('data_consegna') or p['data']);dc.visible=consegna.value
        def toggle(e): dc.visible=consegna.value;page.update()
        consegna.on_change=toggle
        # Segui la data della presenza finché la consegna non è modificata a mano.
        consegna_manuale = bool(p.get('data_consegna'))
        def modifica_consegna(e):
            nonlocal consegna_manuale
            consegna_manuale = True
        def modifica_giorno(e):
            if not consegna_manuale:
                dc.value = day.value
                page.update()
        dc.on_change = modifica_consegna
        day.on_change = modifica_giorno
        def done():
            r=dict(p,data=iso(day),giornata_id=int(gd.value) if gd.visible else p['giornata_id'],posizione=pos.value,superficie=sup.value,importo_dovuto=imp.value,note=note.value,data_consegna=iso(dc) if consegna.value else None)
            expected=giorni.get(str(r['giornata_id']))
            if expected is None and r['giornata_id']==p['giornata_id'] and not nuovo: expected=interpreta_data(p['data']).weekday()
            if expected is None and contesto and r['giornata_id']==contesto['giornata_id']: expected=interpreta_data(contesto['data']).weekday()
            if expected is not None and interpreta_data(r['data']).weekday()!=expected: raise ValueError('Data non coerente con la giornata di mercato.')
            if consegna.value and not r['data_consegna']: raise ValueError('Indicare data consegna.')
            if any(x['id']!=r['id'] and all(x[k]==r[k] for k in ('spondista_id','giornata_id','data')) for x in carica()['presenze']): raise ValueError('Presenza già registrata.')
            commit('presenze',r)
        form('Presenza – '+a['cognome'],[day,gd,pos,sup,imp,consegna,dc,note],done,lambda:scheda(a))
    def versamento(a,p,v=None):
        existing=v is not None
        _,_,res=stato(p,carica()['versamenti']);v=v or {'id':id_nuovo(),'presenza_id':p['id'],'importo':str(res or p['importo_dovuto'])}
        dv=data('Data effettiva versamento',v.get('data_versamento') or date.today().isoformat());de=data('Data esibizione',v.get('data_esibizione') or date.today().isoformat());imp=campo('Importo versato (€)',v['importo']);est=campo('Estremi ricevuta (facoltativi)',v.get('estremi'));note=campo('Note',v.get('note'))
        form('Versamento esibito',[dv,de,imp,est,note],lambda:commit('versamenti',dict(v,data_versamento=iso(dv),data_esibizione=iso(de),importo=imp.value,estremi=est.value,note=note.value)),lambda:scheda(a),on_delete=(lambda:elimina_record(a,'versamenti',v)) if existing else None)
    def elimina_record(a,k,r):
        err=ft.Text(color=ft.Colors.RED_700)
        def ok(e):
            try:
                d=vuoto();d['eliminazioni']={k:[r['id']]};salva(d)
                page.pop_dialog();scheda(a)
            except Exception as exc: err.value=str(exc);page.update()
        page.show_dialog(ft.AlertDialog(modal=True,title=ft.Text('Elimina '+('versamento' if k=='versamenti' else 'presenza')),
            content=ft.Column([ft.Text('Confermi l’eliminazione definitiva?'),err],tight=True),
            actions=[ft.TextButton('Annulla',on_click=lambda e:page.pop_dialog()),ft.TextButton('Elimina',on_click=ok)]))
    def conferma_eliminazione(a):
        err = ft.Text(color=ft.Colors.RED_700)
        def ok(e):
            try:
                elimina(a['id'])
            except Exception as exc:
                err.value = str(exc)
                page.update()
                return
            page.pop_dialog()
            refresh()
        page.show_dialog(ft.AlertDialog(modal=True,
            title=ft.Text('Elimina anagrafica spuntista'),
            content=ft.Column([ft.Text(f"Eliminare definitivamente {a['cognome']} {a['nome']}?"),
                               ft.Text('Operazione irreversibile.'), err], tight=True),
            actions=[ft.TextButton('Annulla', on_click=lambda e: page.pop_dialog()),
                     ft.TextButton('Elimina', on_click=ok)]))
    printing = False

    async def stampa(a,p,button):
        nonlocal printing
        if printing:
            return
        if not printer or not printer.address:
            if printer is not None:
                dialog_stampante(page,printer,permission,lambda:None)
            return
        printing=True
        button.disabled=True
        page.update()
        dialog_open=False
        try:
            archive=carica()
            current=next((x for x in archive['presenze'] if x['id']==p['id']),None)
            if current is None or current!=p:
                raise ValueError('La presenza è cambiata. Riaprire la scheda.')
            if any(v['presenza_id']==p['id'] for v in archive['versamenti']):
                raise ValueError('Sono presenti versamenti: non stampare una nuova richiesta di pagamento.')
            payload=esc.prestampato(esc.carica_config(),a,current,
                                     mercato=contesto.get('giornata','') if contesto else '',
                                     luogo=luoghi.get(str(p['giornata_id']),''))
            await autorizza_bluetooth(permission)
            await asyncio.to_thread(printer.invia,payload)
            # La scrittura Bluetooth non prova che la carta sia uscita.
            if page.route != '/spuntisti':
                return
            err=ft.Text(color=ft.Colors.RED_700)
            def riabilita(e=None):
                nonlocal printing
                printing=False
                button.disabled=False
                page.update()
            def chiudi(e=None):
                page.pop_dialog()
                riabilita()
            def conferma(e):
                try:
                    latest=carica()
                    fresh=next((x for x in latest['presenze'] if x['id']==p['id']),None)
                    if fresh is None or fresh!=current:
                        raise ValueError('Presenza modificata: verificare la consegna manualmente.')
                    if not fresh.get('data_consegna'):
                        if any(v['presenza_id']==p['id'] for v in latest['versamenti']):
                            raise ValueError('Versamento registrato nel frattempo: verificare manualmente.')
                        commit('presenze',dict(fresh,data_consegna=date.today().isoformat()))
                except Exception as exc:
                    err.value='Stampa inviata, consegna non aggiornata: '+str(exc);page.update();return
                chiudi()
                scheda(a)
            page.show_dialog(ft.AlertDialog(modal=True,
                title=ft.Text('Conferma stampa e consegna'),on_dismiss=riabilita,
                content=ft.Column([ft.Text('Il documento è uscito correttamente ed è stato consegnato?'),err],tight=True),
                actions=[ft.TextButton('No / annulla',on_click=chiudi),
                         ft.Button('Sì, conferma',on_click=conferma)]))
            dialog_open=True
        except Exception as exc:
            page.show_dialog(ft.AlertDialog(modal=True,
                title=ft.Text('Stampa non completata'),
                content=ft.Text(str(exc)+'\nLa presenza è conservata. Nessuna nuova consegna registrata. Controllare la carta prima di riprovare.'),
                actions=[ft.TextButton('Chiudi',on_click=lambda e:page.pop_dialog())]))
        finally:
            if not dialog_open:
                printing=False
                button.disabled=False
                page.update()

    def scheda(a):
        archive=carica(); a=next(x for x in archive['anagrafiche'] if x['id']==a['id']); ps=sorted([p for p in archive['presenze'] if p['spondista_id']==a['id']],key=lambda p:p['data'],reverse=True)
        controls=[ft.TextButton('← Archivio spuntisti',on_click=lambda e:refresh()),ft.Text(a['cognome']+' '+a['nome'],size=20,weight=ft.FontWeight.BOLD),ft.Text(' · '.join(filter(None,[a['partita_iva'],a['codice_fiscale'],a['comune'],a['indirizzo']])))]
        if a['note']:controls.append(ft.Text('Note:\n'+a['note'],selectable=True))
        if scrivibile:
            controls.append(ft.TextButton('Modifica anagrafica',on_click=lambda e:anagrafica(a)))
            current=next((p for p in ps if contesto and p['giornata_id']==contesto['giornata_id'] and p['data']==interpreta_data(contesto['data']).isoformat()),None)
            if not current: controls.append(ft.Button('Registra presenza',on_click=lambda e:presenza(a)))
        if elimina is not None and not ps:
            controls.append(ft.TextButton(content=ft.Text("Elimina anagrafica", color=ft.Colors.RED_700), on_click=lambda e:conferma_eliminazione(a)))
        for p in ps:
            status,total,res=stato(p,archive['versamenti']); luogo=luoghi.get(str(p['giornata_id']),str(p['giornata_id']))
            colore = ft.Colors.GREEN_800 if status == "Versamento esibito" else ft.Colors.RED_700
            items=[ft.Text(f"{data_visibile(p['data'])} – {luogo}",weight=ft.FontWeight.BOLD,color=colore),ft.Text(f'{status} · Dovuto € {p["importo_dovuto"]} · Documentato € {total} · Residuo € {res}',color=colore),ft.Text('Consegna: '+(data_visibile(p['data_consegna']) if p['data_consegna'] else '—'))]
            if scrivibile:
                if not any(v['presenza_id']==p['id'] for v in archive['versamenti']):
                    items.extend([ft.TextButton('Modifica presenza / consegna',on_click=lambda e,p=p:presenza(a,p)),ft.TextButton('Elimina presenza',on_click=lambda e,p=p:elimina_record(a,'presenze',p))])
                if printer is not None and contesto and p['giornata_id']==contesto['giornata_id'] and p['data']==interpreta_data(contesto['data']).isoformat() and not any(v['presenza_id']==p['id'] for v in archive['versamenti']):
                    async def print_click(e,p=p,a=a):
                        await stampa(a,p,e.control)
                    items.append(ft.Button('Ristampa prestampato' if p.get('data_consegna') else 'Stampa prestampato',
                                           icon=ft.Icons.PRINT,on_click=print_click))
                items.append(ft.TextButton('Registra versamento',on_click=lambda e,p=p:versamento(a,p)))
            for v in archive['versamenti']:
                if v['presenza_id']==p['id']:
                    items.append(ft.Text(f"€ {v['importo']} · versato {data_visibile(v['data_versamento'])} · esibito {data_visibile(v['data_esibizione'])} · {v['estremi']}"))
                    if scrivibile: items.extend([ft.TextButton('Modifica versamento',on_click=lambda e,p=p,v=v:versamento(a,p,v)),ft.TextButton('Elimina versamento',on_click=lambda e,v=v:elimina_record(a,'versamenti',v))])
            controls.append(ft.Container(content=ft.Column(items),padding=10,bgcolor=ft.Colors.BLUE_GREY_50,border_radius=8))
        root.controls=controls;page.update()
    def esporta(e):
        try:
            path=report(filtra(carica(),query.value or '',anno.value or ''),query.value or '',anno.value or '')
            errore.color=ft.Colors.GREEN_800;errore.value='PDF creato: '+str(path)
        except Exception as exc: errore.color=ft.Colors.RED_700;errore.value=str(exc)
        page.update()
    def refresh(e=None,update=True):
        root.controls=[query,anno,solo]+([ft.Button("Esporta report PDF",on_click=esporta)] if report else [])+([ft.Button('Nuovo spuntista',on_click=lambda e:anagrafica())] if scrivibile else [])+[errore,lista]
        try:
            archive=carica();q=(query.value or '').casefold().strip();lista.controls=[];errore.value='';errore.color=ft.Colors.RED_700
            for a in filtra(archive,q,anno.value or ''):
                current=next((p for p in archive['presenze'] if contesto and p['spondista_id']==a['id'] and p['giornata_id']==contesto['giornata_id'] and p['data']==interpreta_data(contesto['data']).isoformat()),None)
                if solo.value and not current:continue
                label=a['cognome']+' '+a['nome']+(' · '+stato(current,archive['versamenti'])[0] if current else '')
                colore = None
                if current:
                    colore = ft.Colors.GREEN_800 if stato(current,archive['versamenti'])[0] == 'Versamento esibito' else ft.Colors.RED_700
                lista.controls.append(ft.TextButton(content=ft.Text(label,color=colore),on_click=lambda e,a=a:scheda(a)))
            if not lista.controls:lista.controls.append(ft.Text('Nessuno spuntista corrispondente.'))
        except Exception as exc:errore.value=str(exc)
        if update:page.update()
    query.on_change=refresh;anno.on_change=refresh;solo.on_change=refresh;refresh(update=False);return root
