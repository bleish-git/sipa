"""Inserimento guidato della password tecnica al primo avvio dopo la migrazione."""
from db_settings import read_settings, test_connection, save_settings
from credential_store import save_password


def launch_password_setup():
    import flet as ft

    def app(page: ft.Page):
        cfg = read_settings()
        page.title = 'SIPA – Configurazione password PostgreSQL'
        page.window.width = 540
        page.window.height = 390
        field = ft.TextField(label='Password PostgreSQL', password=True, can_reveal_password=True, width=440)
        status = ft.Text(color=ft.Colors.RED_700, selectable=True)

        def submit(e):
            try:
                secret = field.value or ''
                if not secret:
                    raise ValueError('Inserire la password PostgreSQL.')
                test_connection(cfg, password=secret)
                save_password(cfg, secret)
                save_settings(cfg)
                field.value = ''
                status.color = ft.Colors.GREEN_700
                status.value = 'Credenziali salvate. Chiudere la finestra e riavviare SIPA.'
                save.disabled = True
            except Exception as exc:
                status.value = str(exc)
            page.update()

        save = ft.Button('Verifica e salva in Keyring', on_click=submit)
        page.add(ft.Container(padding=25, content=ft.Column([
            ft.Text('SIPA 0.76.3 – Credenziali PostgreSQL', size=23, weight=ft.FontWeight.BOLD),
            ft.Text(f"Connessione: {cfg['host']}:{cfg['port']}/{cfg['database']} – {cfg['username']}"),
            ft.Text('Inserire la password tecnica. Verrà verificata e conservata nel portafoglio di sistema.'),
            field, save, status
        ], tight=True, spacing=15)))

    ft.run(app)
