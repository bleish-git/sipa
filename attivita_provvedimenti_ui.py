"""Dialoghi Flet per lo storico provvedimenti del fascicolo."""
from datetime import date
from pathlib import Path
from unicodedata import normalize
import flet as ft
import attivita_provvedimenti as api

def apri_provvedimenti(page, user, aid, editable, on_close):
    uid, actor = user['id'], user['username']
    lista = ft.Column(spacing=8)
    errore = ft.Text(color=ft.Colors.RED_700)

    def aggiorna():
        try:
            lista.controls.clear()
            for p in api.elenco(uid,aid):
                lista.controls.append(ft.Container(padding=10,bgcolor=ft.Colors.BLUE_GREY_50,border_radius=8,
                    content=ft.Row([ft.Column([ft.Text(api.intestazione(p),weight=ft.FontWeight.BOLD),
                        ft.Text(p['descrizione'] or '—',size=12)],expand=True),
                        ft.IconButton(ft.Icons.CHEVRON_RIGHT,tooltip='Dettaglio',on_click=lambda e,r=p: dettaglio(r))])))
            if not lista.controls: lista.controls.append(ft.Text('Nessun provvedimento registrato.'))
            errore.value=''
        except Exception as exc:
            errore.value=str(exc)
        page.update()

    def dettaglio(record=None):
        record=record or {}
        pid=record.get('id')
        err=ft.Text(color=ft.Colors.RED_700)
        files=ft.Column()
        controls={}
        for key,label,value,multi in [
            ('data','Data (GG/MM/AAAA)',date.today().strftime('%d/%m/%Y'),False),
            ('numero','Numero atto','',False),('protocollo','Numero protocollo','',False),
            ('descrizione','Descrizione','',True),('note','Note','',True),
            ('data_sospensione_inizio','Inizio sospensione (GG/MM/AAAA)','',False),
            ('data_sospensione_fine','Fine sospensione (GG/MM/AAAA)','',False)]:
            controls[key]=ft.TextField(label=label,value=record.get(key,value),read_only=not editable,
                multiline=multi,min_lines=2 if multi else 1,max_lines=4 if multi else 1)
        tipi=[r['nome'] for r in api.elenco_tipologie(uid)]
        controls['tipologia']=ft.Dropdown(label='Tipologia',
            value=record.get('tipologia', 'SCIA' if 'SCIA' in tipi else (tipi[0] if tipi else None)),
            options=[ft.dropdown.Option(t) for t in tipi],disabled=not editable)
        controls['stato']=ft.Dropdown(label='Stato',value=record.get('stato','Non applicabile'),
            options=[ft.dropdown.Option(t) for t in api.STATI],disabled=not editable)

        async def esporta(fid):
            try:
                nome, raw=api.scarica(uid,aid,pid,fid)
                # Flet desktop restituisce il percorso; scriviamo anche esplicitamente
                # perché src_bytes non è gestito da tutti i client desktop.
                target=await ft.FilePicker().save_file(file_name=nome,dialog_title='Salva allegato')
                if target: Path(target).write_bytes(raw)
            except Exception as exc:
                err.value=str(exc);page.update()

        def refresh_files():
            files.controls.clear()
            if pid is None:
                files.controls.append(ft.Text('Salvare prima il provvedimento.'))
                return
            for a in api.allegati(uid,aid,pid):
                async def download(e, fid=a['id']):
                    await esporta(fid)
                files.controls.append(ft.Row([ft.TextButton(a['nome'],icon=ft.Icons.DOWNLOAD,on_click=download),
                    ft.Text(f"{a['dimensione']/1024:.1f} KiB",size=11)],wrap=True))
            if not files.controls: files.controls.append(ft.Text('Nessun allegato.'))

        async def carica(e):
            try:
                picked=await ft.FilePicker().pick_files(allow_multiple=False,with_data=False)
                if not picked: return
                f=picked[0]
                path=Path(f.path)
                if path.stat().st_size>api.MAX_ALLEGATO:
                    raise ValueError('File superiore a 20 MiB.')
                api.carica(uid,actor,aid,pid,f.name,path.read_bytes())
                refresh_files()
                err.value=''
            except Exception as exc: err.value=str(exc)
            page.update()

        def salva(e):
            try:
                new_id=api.salva(uid,actor,aid,{k:c.value for k,c in controls.items()},pid)
                page.pop_dialog()
                aggiorna()
                if pid is None:
                    dettaglio(next(p for p in api.elenco(uid,aid) if p['id']==new_id))
            except Exception as exc:
                err.value=str(exc);page.update()

        def close(e):
            page.pop_dialog()
            aggiorna()
        body=[controls[k] for k in ('data','tipologia','numero','protocollo','descrizione','stato','note',
            'data_sospensione_inizio','data_sospensione_fine')]
        body.extend([ft.Text('Allegati',weight=ft.FontWeight.BOLD),files])
        if editable and pid is not None:
            body.append(ft.OutlinedButton('Carica file (max 20 MiB)',icon=ft.Icons.UPLOAD_FILE,on_click=carica))
        body.append(err)
        refresh_files()
        actions=[ft.TextButton('Chiudi',on_click=close)]
        if editable: actions.append(ft.Button('Salva',icon=ft.Icons.SAVE,on_click=salva))
        page.show_dialog(ft.AlertDialog(modal=True,title=ft.Text('Provvedimento / pratica'),
            content=ft.Container(width=650,height=480,content=ft.Column(body,scroll=ft.ScrollMode.AUTO)),actions=actions))

    def close(e):
        page.pop_dialog()
        on_close()
    actions=[ft.TextButton('Chiudi',on_click=close)]
    if editable:
        actions.append(ft.OutlinedButton('Gestisci tipologie',icon=ft.Icons.CATEGORY,on_click=lambda e: gestisci_tipologie(page,user,aggiorna)))
        actions.append(ft.Button('Nuovo provvedimento',icon=ft.Icons.ADD,on_click=lambda e: dettaglio()))
    page.show_dialog(ft.AlertDialog(modal=True,title=ft.Text('Provvedimenti e pratiche — dal più recente'),
        content=ft.Container(width=760,height=480,content=ft.Column([errore,lista],scroll=ft.ScrollMode.AUTO)),actions=actions))
    aggiorna()

def gestisci_tipologie(page, user, on_close=lambda:None):
    """Catalogo generale: stesso permesso di modifica attività."""
    uid,actor=user['id'],user['username']
    selected=None
    nome=ft.TextField(label='Denominazione',max_length=80)
    sosp=ft.Checkbox(label='Produce sospensione dell’attività',value=False)
    msg=ft.Text(color=ft.Colors.RED_700,selectable=True)
    records=ft.Column(spacing=4)
    def scegli(r):
        nonlocal selected
        selected=r['nome']
        nome.value=selected
        sosp.value=r['sospensione']
        msg.value=''
        page.update()
    def nuovo(e=None):
        nonlocal selected
        selected=None
        nome.value=''
        sosp.value=False
        msg.value=''
        page.update()
    def aggiorna():
        records.controls.clear()
        for r in api.elenco_tipologie(uid):
            records.controls.append(ft.Row([
                ft.Column([ft.Text(r['nome'],weight=ft.FontWeight.BOLD),
                           ft.Text('Sospensiva' if r['sospensione'] else 'Non sospensiva',size=11)],expand=True),
                ft.IconButton(ft.Icons.EDIT,tooltip='Modifica',on_click=lambda e,r=r: scegli(r)),
                ft.IconButton(ft.Icons.DELETE_OUTLINE,tooltip='Elimina',on_click=lambda e,r=r: conferma(r))]))
    def salva(e):
        nonlocal selected
        try:
            api.salva_tipologia(uid,actor,nome.value,sosp.value,selected)
            selected=normalize('NFC',nome.value.strip())
            msg.value='Tipologia salvata.'
            msg.color=ft.Colors.GREEN_700
            aggiorna()
        except Exception as exc:
            msg.value=str(exc);msg.color=ft.Colors.RED_700
        page.update()
    def conferma(r):
        def elimina(e):
            page.pop_dialog()
            try:
                api.elimina_tipologia(uid,actor,r['nome'])
                if selected==r['nome']: nuovo()
                aggiorna()
                msg.value='Tipologia eliminata.';msg.color=ft.Colors.GREEN_700
            except Exception as exc:
                msg.value=str(exc);msg.color=ft.Colors.RED_700
            page.update()
        page.show_dialog(ft.AlertDialog(modal=True,title=ft.Text('Elimina tipologia'),
            content=ft.Text('Eliminare '+r['nome']+'? Le tipologie in uso non possono essere cancellate.'),
            actions=[ft.TextButton('Annulla',on_click=lambda e:page.pop_dialog()),ft.Button('Elimina',on_click=elimina)]))
    def close(e):
        page.pop_dialog()
        on_close()
    aggiorna()
    page.show_dialog(ft.AlertDialog(modal=True,title=ft.Text('Tipologie dei provvedimenti'),
        content=ft.Container(width=640,height=460,content=ft.Column([msg,nome,sosp,ft.Divider(),records],scroll=ft.ScrollMode.AUTO)),
        actions=[ft.OutlinedButton('Nuova',on_click=nuovo),ft.Button('Salva tipologia',on_click=salva),ft.TextButton('Chiudi',on_click=close)]))
