"""Acquisizione guidata CIE. Callback esplicito, nessuna dipendenza dal mercatino."""
import asyncio
import flet as ft
from cie_parser import FIELDS, parse, _mrz

async def acquisisci_cie(page, permission, on_confirm=None):
    """Apre un lettore riutilizzabile. on_confirm(dict) solo dopo verifica manuale."""
    try:
        import flet_camera as fc
        import flet_permission_handler as fph
        if permission is None:raise RuntimeError()
        granted=await permission.request(fph.Permission.CAMERA)
        if granted is None or granted.name.upper()!='GRANTED':
            raise PermissionError()
    except Exception:
        page.show_dialog(ft.AlertDialog(modal=True,title=ft.Text('Fotocamera non disponibile'),
            content=ft.Text('Consentire l’accesso alla fotocamera nelle impostazioni Android. La compilazione manuale rimane disponibile.'),
            actions=[ft.TextButton('Chiudi',on_click=lambda e:page.pop_dialog())]))
        return

    from cie_ocr_android import riconosci
    sides={'fronte':None,'retro':None}
    pending=None
    closed=False
    busy=False
    initialized=False
    cam=fc.Camera(height=250,preview_enabled=True)
    status=ft.Text('Attivazione fotocamera…')
    mark=ft.Text('Fronte: da acquisire · Retro: da acquisire')
    body=ft.Column(scroll=ft.ScrollMode.AUTO,spacing=8)
    dialog=ft.AlertDialog(modal=True,title=ft.Text('Acquisisci CIE'),
        content=ft.Container(width=520,height=min(560,max(260,(page.height or 650)-190)),content=body))

    def dismissed(e=None):
        nonlocal closed
        closed=True
        if pending is not None and not pending.done():pending.cancel()
        sides.update(fronte=None,retro=None)
    def cancel(e=None):
        if not busy:
            dismissed()
            page.pop_dialog()
    dialog.on_dismiss=dismissed

    async def frame(e):
        # Si riceve soltanto il primo fotogramma dopo lo scatto esplicito.
        if pending is not None and not pending.done() and e.bytes:
            pending.set_result(bytes(e.bytes))
    cam.on_stream_image=frame

    def buttons():
        front_btn.disabled=busy or not initialized
        back_btn.disabled=busy or not initialized or sides['fronte'] is None
        review_btn.disabled=busy or any(v is None for v in sides.values())
        close_btn.disabled=busy
        mark.value=' · '.join(k.capitalize()+(': acquisito' if v is not None else ': da acquisire') for k,v in sides.items())
        if not closed:page.update()

    async def take(lato):
        nonlocal pending,busy
        if busy or closed or not initialized:return
        busy=True;raw=None;started=False
        status.value='Acquisizione '+lato+'… mantieni fermo il documento.';buttons()
        try:
            if not await cam.supports_image_streaming():
                raise RuntimeError('Stream non supportato.')
            pending=asyncio.get_running_loop().create_future()
            await cam.start_image_stream();started=True
            try:raw=await asyncio.wait_for(pending,timeout=8)
            finally:
                await cam.stop_image_stream();started=False;pending=None
            if closed:return
            status.value='Riconoscimento locale in corso…';page.update()
            lines=await asyncio.to_thread(riconosci,raw,lato)
            if closed:return
            data,warnings,mrz=parse(lines if lato=='fronte' else [],lines if lato=='retro' else [])
            count=sum(bool(data[k]) for k in ('nome','cognome','numero_cie','data_nascita','data_emissione','data_scadenza'))
            if lato=='fronte' and count<2:
                status.value='Fronte non riconosciuto. Avvicinare il documento e riprovare.';return
            if lato=='retro' and not (mrz or data['codice_fiscale'] or data['residenza_documento']):
                status.value='Retro non riconosciuto. Inquadrare codice fiscale, residenza e MRZ.';return
            sides[lato]=lines
            status.value=('Fronte acquisito. Girare la carta e acquisire il retro.' if lato=='fronte' else
                          ('Retro acquisito. MRZ verificata.' if mrz else 'Retro acquisito, MRZ non verificata: riprovare o controllare i dati a mano.'))
        except asyncio.CancelledError:
            pass
        except Exception:
            if not closed:status.value='Acquisizione non riuscita. Riprovare; se persiste, compilare manualmente.'
        finally:
            raw=None
            if started:
                try:await cam.stop_image_stream()
                except Exception:pass
            pending=None;busy=False
            if not closed:buttons()

    async def front(e):await take('fronte')
    async def back(e):await take('retro')
    front_btn=ft.Button('Acquisisci fronte',on_click=front,disabled=True)
    back_btn=ft.Button('Acquisisci retro',on_click=back,disabled=True)
    close_btn=ft.TextButton('Annulla',on_click=cancel)
    review_btn=ft.Button('Verifica dati',disabled=True)

    def review(e):
        if closed or busy or any(v is None for v in sides.values()):return
        front_values,_,_=parse(sides['fronte'],[])
        rear=_mrz(sides['retro'])
        if rear and front_values['numero_cie'] and front_values['numero_cie']!=rear['numero_cie']:
            status.value='Numero CIE discordante tra fronte e retro. Ripetere le acquisizioni sullo stesso documento.'
            page.update()
            return
        values,warnings,valid=parse(sides['fronte'],sides['retro'])
        sides.update(fronte=None,retro=None)
        fields={k:ft.TextField(label=label,value=values[k],read_only=k=='residenza_documento') for k,label in FIELDS.items()}
        confirm=ft.Checkbox(label='Ho verificato i dati sul documento e la residenza attuale',value=False)
        use=ft.Button('Usa dati' if on_confirm is not None else 'Chiudi',disabled=True)
        def changed(e):
            use.disabled=not confirm.value;page.update()
        confirm.on_change=changed
        def finish(e):
            if not confirm.value:return
            result={k:(f.value or '').strip() for k,f in fields.items() if k!='residenza_documento'}
            dismissed()
            page.pop_dialog()
            if on_confirm is not None:on_confirm(result)
        use.on_click=finish
        dialog.title=ft.Text('Verifica dati CIE')
        body.controls=[ft.Text('MRZ: checksum '+('validi' if valid else 'non verificati')+' (non prova l’autenticità).'),
            *[ft.Text(w,color=ft.Colors.ORANGE_900) for w in warnings],
            ft.Text('I dati non riconosciuti possono essere inseriti manualmente.'),
            *fields.values(),confirm]
        dialog.actions=[ft.TextButton('Annulla',on_click=cancel),use]
        page.update()
    review_btn.on_click=review
    body.controls=[ft.Text('Inquadrare la carta intera, orizzontale, ben illuminata, senza riflessi. Nessun accesso al microfono.'),
                   cam,status,mark,ft.Row([front_btn,back_btn],wrap=True)]
    dialog.actions=[close_btn,review_btn]
    page.show_dialog(dialog)
    try:
        from flet_camera import CameraLensDirection, ResolutionPreset
        cameras=await cam.get_available_cameras()
        camera=next((c for c in cameras if c.lens_direction==CameraLensDirection.BACK),None)
        if camera is None:raise RuntimeError('Fotocamera posteriore assente.')
        await cam.initialize(camera,ResolutionPreset.VERY_HIGH,enable_audio=False)
        if closed:return
        initialized=True;status.value='Inquadra il fronte e premi Acquisisci fronte.'
    except Exception:
        if closed:return
        status.value='Impossibile inizializzare la fotocamera. Chiudere e utilizzare la compilazione manuale.'
    buttons()
