"""Credenziali PostgreSQL SIPA nel portafoglio del sistema operativo.

Non usa variabili d'ambiente né backend keyring su file/plaintext.
"""
import hashlib
import json
import sys

SERVICE = 'SIPA/PostgreSQL/v1'


class CredentialError(RuntimeError):
    pass


def _keyring():
    try:
        import keyring
        backend = keyring.get_keyring()
        module = type(backend).__module__
        name = type(backend).__name__
        # Fail closed: non usare keyrings.alt, file, null o backend sconosciuti.
        allowed = ((sys.platform == 'win32' and module.startswith('keyring.backends.Windows')
                    and name == 'WinVaultKeyring') or
                   (sys.platform.startswith('linux') and module.startswith('keyring.backends.SecretService')
                    and name == 'Keyring') or
                   (sys.platform == 'darwin' and module.startswith('keyring.backends.macOS')
                    and name == 'Keyring'))
        if not allowed:
            raise CredentialError('Portafoglio sicuro non disponibile. Configurare Windows Credential Manager '
                                  'o Linux Secret Service (GNOME Keyring) e sbloccarlo. '
                                  f'Backend non autorizzato: {module}.{name}.')
        return keyring
    except CredentialError:
        raise
    except Exception as exc:
        raise CredentialError('Impossibile accedere al portafoglio del sistema operativo.') from exc


def identity(cfg):
    if cfg.get('driver') != 'postgresql':
        raise ValueError('Le credenziali sono previste solo per PostgreSQL')
    fields = [str(cfg.get('host', '')).strip().lower(), str(int(cfg.get('port') or 5432)),
              str(cfg.get('database', '')).strip(), str(cfg.get('username', '')).strip()]
    if not all(fields):
        raise ValueError('Identificativo connessione PostgreSQL incompleto')
    return 'db-' + hashlib.sha256(json.dumps(fields, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def get_password(cfg, *, required=True):
    try:
        result = _keyring().get_password(SERVICE, identity(cfg))
    except CredentialError:
        raise
    except Exception as exc:
        raise CredentialError('Lettura della password PostgreSQL dal portafoglio non riuscita.') from exc
    if required and not result:
        raise CredentialError('Password PostgreSQL non presente nel portafoglio. '
                              'Avviare SIPA e configurarla, oppure eseguire python cli.py --set-db-password.')
    return result


def save_password(cfg, password):
    if not isinstance(password, str) or not password:
        raise ValueError('Inserire una password PostgreSQL non vuota.')
    try:
        _keyring().set_password(SERVICE, identity(cfg), password)
        if get_password(cfg) != password:
            raise CredentialError('Impossibile verificare il salvataggio della password nel portafoglio.')
    except CredentialError:
        raise
    except Exception as exc:
        raise CredentialError('Salvataggio della password PostgreSQL nel portafoglio non riuscito.') from exc


def delete_password(cfg):
    try:
        kr = _keyring()
        if kr.get_password(SERVICE, identity(cfg)) is not None:
            kr.delete_password(SERVICE, identity(cfg))
    except CredentialError:
        raise
    except Exception as exc:
        raise CredentialError('Eliminazione della password PostgreSQL non riuscita.') from exc
