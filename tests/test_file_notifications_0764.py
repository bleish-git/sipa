"""Regression tests: exported files open only on explicit click."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import subprocess

from file_notifications import notify_document, open_document, DISPLAY_MS


class FileNotificationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.file = Path(self.temp.name) / "scheda attività (1).pdf"
        self.file.write_bytes(b'%PDF')
        self.page = Mock()

    def test_notification_path_and_action(self):
        with patch('file_notifications.open_document') as launch:
            notify_document(self.page, self.file)
            bar = self.page.show_dialog.call_args.args[0]
            self.assertEqual(bar.duration, DISPLAY_MS)
            self.assertFalse(bar.persist)
            self.assertEqual(bar.action, 'Apri')
            self.assertTrue(bar.show_close_icon)
            self.assertEqual(bar.content.spans[1].text, str(self.file))
            launch.assert_not_called()
            bar.content.spans[1].on_click(None)
            bar.on_action(None)
            self.assertEqual(launch.call_count, 2)
            launch.assert_called_with(self.file)

    def test_missing_file_and_open_failure(self):
        with patch('file_notifications.open_document', side_effect=OSError('nessuna associazione')):
            notify_document(self.page, self.file)
            self.page.show_dialog.call_args.args[0].on_action(None)
            message = self.page.show_dialog.call_args.args[0].content.value
            self.assertIn('Impossibile aprire', message)
        with self.assertRaises(FileNotFoundError):
            open_document(self.file.with_name('inesistente.pdf'))
        unsafe = self.file.with_suffix('.exe'); unsafe.touch()
        with self.assertRaises(ValueError):
            open_document(unsafe)

    def test_platform_launch_no_shell(self):
        with patch('file_notifications.sys.platform', 'win32'), patch('file_notifications.os.startfile', create=True) as launch:
            open_document(self.file)
            launch.assert_called_once_with(str(self.file.resolve()))
        for platform, command in [('linux', 'xdg-open'), ('darwin', 'open')]:
            with patch('file_notifications.sys.platform', platform), patch('file_notifications.subprocess.Popen') as popen:
                popen.return_value.wait.return_value = 0
                open_document(self.file)
                popen.assert_called_once_with([command, str(self.file.resolve())],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                popen.return_value.wait.return_value = 1
                with self.assertRaises(OSError):
                    open_document(self.file)
                popen.return_value.wait.side_effect = subprocess.TimeoutExpired(command, .5)
                open_document(self.file)
