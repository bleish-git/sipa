"""Viste Flet per configurazione permanente e scelta permanente della stampante."""
import asyncio
import base64
import flet as ft
import bluetooth_printer as bt
import stampa_escpos as esc

def configurazione(page, picker, torna):
    config=esc.carica_config()
    logo=config['logo']
    fields={k:ft.TextField(label=label,value=config[k],multiline=k in ('causale','footer'))
            for k,label in [('ente','Denominazione ente *'),('ufficio','Ufficio / Corpo *'),
                            ('beneficiario','Beneficiario *'),('iban','IBAN *'),
                            ('causale','Modello causale *'),('footer','Testo a piè di pagina')]}
    preview=ft.Image(src=base64.b64decode(logo) if logo else 'logo-sipa.png',width=150,height=115,visible=bool(logo))
    status=ft.Text('Logo presente' if logo else 'Nessun logo')
    err=ft.Text(color=ft.Colors.RED_700)
    def aggiorna_logo():
        preview.visible=bool(logo)
        preview.src=base64.b64decode(logo) if logo else 'logo-sipa.png'
        status.value='Logo presente (bianco e nero)' if logo else 'Nessun logo'
        page.update()
    async def scegli(e):
        nonlocal logo
        try:
            files=await picker.pick_files(allow_multiple=False,with_data=True,
                    file_type=ft.FilePickerFileType.CUSTOM,allowed_extensions=['png','jpg','jpeg'])
            if not files: return
            f=files[0]
            raw=f.bytes
            if not raw:
                with open(f.path,'rb') as stream: raw=stream.read(esc.MAX_IMAGE+1)
            logo=esc.prepara_logo(raw)
            err.value=''
            aggiorna_logo()
        except Exception as exc:
            err.value=str(exc);page.update()
    def rimuovi(e):
        nonlocal logo
        logo='';aggiorna_logo()
    def salva(e):
        try:
            esc.salva_config(dict({k:f.value for k,f in fields.items()},logo=logo))
        except Exception as exc:
            err.value=str(exc);page.update();return
        torna()
    return [ft.Text('Configurazione permanente sul tablet. Verificare IBAN e causale prima dell’uso.'),
            preview,status,ft.Row([ft.Button('Carica logo',on_click=scegli),
                    ft.TextButton('Rimuovi logo',on_click=rimuovi)],wrap=True),
            *fields.values(),
            ft.Text('Variabili causale: {nominativo}, {nome}, {cognome}, {data_presenza}, {mercato}, {luogo}',size=12),
            err,ft.Button('Salva configurazione',on_click=salva),
            ft.TextButton('Annulla',on_click=lambda e:torna())]

async def autorizza_bluetooth(permission):
    if bt.sdk()>=31:
        if permission is None:
            raise RuntimeError('Servizio autorizzazioni non disponibile.')
        import flet_permission_handler as fph
        result=await permission.request(fph.Permission.BLUETOOTH_CONNECT)
        if result is None or result.name.upper()!='GRANTED':
            raise RuntimeError('Consentire l’accesso ai dispositivi nelle vicinanze.')

def scelta_stampante(page, printer, permission, avanti, on_remove, torna):
    devices={}
    choice=ft.Dropdown(label='Dispositivo Bluetooth associato',options=[])
    status=ft.Text(getattr(printer,'config_error',None) or 'Associa la stampante nelle impostazioni Android, poi aggiorna l’elenco.')
    tested=None
    busy=False
    def blocca(value):
        nonlocal busy
        busy=value
        for c in (choice,refresh_button,settings,test,skip,back):
            c.disabled=value
        use.disabled=value or tested is None or tested!=choice.value
        page.update()
    async def refresh(e):
        nonlocal tested
        if busy:return
        tested=None
        blocca(True)
        try:
            await autorizza_bluetooth(permission)
            items=await asyncio.to_thread(bt.associati)
            devices.clear();devices.update(items)
            choice.options=[ft.dropdown.Option(key=mac,text=name+' — '+mac) for mac,name in items]
            choice.value=printer.address if printer.address in devices else None
            status.value='Seleziona la stampante e avvia la prova.' if items else 'Nessun dispositivo associato.'
        except Exception as exc: status.value=str(exc)
        finally: blocca(False)
    async def settings_open(e):
        if busy:return
        try: await asyncio.to_thread(bt.impostazioni_android)
        except Exception as exc: status.value=str(exc);page.update()
    async def prova(e):
        nonlocal tested
        if busy:return
        tested=None
        target=choice.value
        if target not in devices:
            status.value='Selezionare un dispositivo associato.';page.update();return
        blocca(True)
        status.value='Connessione e stampa di prova in corso…';page.update()
        try:
            await autorizza_bluetooth(permission)
            try:
                logo=esc.carica_config().get('logo','')
            except Exception:
                logo=''
            await asyncio.to_thread(printer.invia,esc.prova_stampa(logo),target)
            tested=target
            status.value='Dati inviati. Se la prova è uscita correttamente, conferma la stampante.'
        except Exception as exc:
            status.value='Prova non riuscita: '+str(exc)
        finally:blocca(False)
    def usa(e):
        if busy:return
        if tested is None or tested!=choice.value:
            status.value='Eseguire la prova per il dispositivo selezionato.';page.update();return
        try:
            printer.seleziona(tested,devices[tested])
        except Exception as exc:
            status.value='Salvataggio non riuscito: '+str(exc);page.update();return
        avanti()
    def salta(e):
        if busy:return
        try:printer.reset()
        except Exception as exc:
            status.value='Rimozione non riuscita: '+str(exc);page.update();return
        on_remove()
    settings=ft.OutlinedButton('Impostazioni Bluetooth Android',on_click=settings_open)
    refresh_button=ft.Button('Aggiorna dispositivi associati',on_click=refresh)
    test=ft.Button('Connetti e stampa prova',on_click=prova)
    use=ft.Button('Prova riuscita: usa questa stampante',disabled=True,on_click=usa)
    skip=ft.OutlinedButton('Rimuovi stampante salvata',on_click=salta,visible=bool(printer.address or getattr(printer,'config_error',None)))
    back=ft.TextButton('Indietro',on_click=lambda e:torna())
    def cambio(e):
        nonlocal tested
        tested=None
        use.disabled=True
        page.update()
    choice.on_change=cambio
    return [ft.Text('Stampante salvata: '+(printer.name or 'nessuna')+
                    '\nLa scelta resta memorizzata su questo dispositivo.'),
            settings,refresh_button,choice,test,status,use,skip,back]

def dialog_stampante(page, printer, permission, on_close):
    """Configurazione contestuale sopra l'anagrafica: i campi restano intatti."""
    def chiudi():
        page.pop_dialog()
        on_close()
    controls=scelta_stampante(page,printer,permission,chiudi,chiudi,chiudi)
    page.show_dialog(ft.AlertDialog(modal=True,title=ft.Text('Configura stampante Bluetooth'),
        content=ft.Container(width=520,height=min(520,max(260,(page.height or 650)-210)),
                             content=ft.Column(controls,scroll=ft.ScrollMode.AUTO))))
