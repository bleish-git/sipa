"""Dialoghi Flet per lo storico provvedimenti del fascicolo."""
from datetime import date
from pathlib import Path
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
                note = ' | '.join(v for v in (p['numero'], 'Prot. '+p['protocollo'] if p['protocollo'] else '',
                    p['stato'], ('Dal '+p['data_sospensione_inizio']+' al '+(p['data_sospensione_fine'] or '—')) if p['data_sospensione_inizio'] else '') if v)
                lista.controls.append(ft.Container(padding=10,bgcolor=ft.Colors.BLUE_GREY_50,border_radius=8,
                    content=ft.Row([ft.Column([ft.Text(p['data']+' · '+p['tipologia'],weight=ft.FontWeight.BOLD),
                        ft.Text(note,size=12),ft.Text(p['descrizione'])],expand=True),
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
        controls['tipologia']=ft.Dropdown(label='Tipologia',value=record.get('tipologia','SCIA'),
            options=[ft.dropdown.Option(t) for t in api.TIPI],disabled=not editable)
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
    if editable: actions.append(ft.Button('Nuovo provvedimento',icon=ft.Icons.ADD,on_click=lambda e: dettaglio()))
    page.show_dialog(ft.AlertDialog(modal=True,title=ft.Text('Provvedimenti e pratiche — dal più recente'),
        content=ft.Container(width=760,height=480,content=ft.Column([errore,lista],scroll=ft.ScrollMode.AUTO)),actions=actions))
    aggiorna()
