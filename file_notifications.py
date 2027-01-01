"""Notifiche delle stampe desktop e apertura esplicita dei documenti locali."""
import os
from pathlib import Path
import subprocess
import sys

import flet as ft

DISPLAY_MS = 15000


def open_document(path):
    """Avvia il visualizzatore associato dal sistema, senza passare da una shell."""
    target = Path(path).expanduser().resolve(strict=True)
    if not target.is_file():
        raise ValueError('Il documento non è un file.')
    if target.suffix.lower() not in ('.pdf', '.docx'):
        raise ValueError('Formato documento non supportato.')
    if sys.platform == 'win32':
        os.startfile(str(target))
        return
    if sys.platform == 'darwin':
        command = 'open'
    elif sys.platform.startswith('linux'):
        command = 'xdg-open'
    else:
        raise RuntimeError('Apertura documenti non disponibile su questo sistema.')
    process = subprocess.Popen([command, str(target)], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    try:
        code = process.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        # Il programma associato può restare aperto per tutta la lettura.
        return
    if code:
        raise OSError('Il sistema non ha trovato un programma per aprire il documento.')


def notify_document(page, path, message='PDF creato'):
    """Mostra il percorso cliccabile e il comando Apri per 15 secondi."""
    target = Path(path).expanduser().absolute()
    def open_file(e=None):
        try:
            open_document(target)
        except Exception as exc:
            page.show_dialog(ft.SnackBar(
                ft.Text('Impossibile aprire il documento: ' + str(exc), color=ft.Colors.WHITE),
                bgcolor=ft.Colors.RED_700, duration=10000, show_close_icon=True))
    content = ft.Text(
        spans=[
            ft.TextSpan(message + ':\n'),
            ft.TextSpan(str(target),
                        style=ft.TextStyle(decoration=ft.TextDecoration.UNDERLINE,
                                           color=ft.Colors.WHITE),
                        semantics_label='Apri documento ' + target.name,
                        on_click=open_file),
        ],
        color=ft.Colors.WHITE,
    )
    page.show_dialog(ft.SnackBar(
        content, bgcolor=ft.Colors.GREEN_700, duration=DISPLAY_MS,
        action='Apri', on_action=open_file, persist=False,
        show_close_icon=True, close_icon_color=ft.Colors.WHITE,
    ))
