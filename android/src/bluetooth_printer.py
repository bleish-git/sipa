"""Android Bluetooth Classic RFCOMM / SPP. Nessun dato trasmesso in rete.
Il completamento del write NON certifica l'uscita della carta.
"""
import threading
import time

SPP_UUID='00001101-0000-1000-8000-00805f9b34fb'

def _java(name):
    try:
        from jnius import autoclass
    except ImportError as exc:
        raise RuntimeError('Stampa Bluetooth disponibile solo nella build Android di SIPAdroid.') from exc
    return autoclass(name)

def sdk():
    return int(_java('android.os.Build$VERSION').SDK_INT)

def _adapter():
    a=_java('android.bluetooth.BluetoothAdapter').getDefaultAdapter()
    if a is None:
        raise RuntimeError('Bluetooth non disponibile.')
    if not a.isEnabled():
        raise RuntimeError('Attivare il Bluetooth nelle impostazioni Android.')
    return a

def associati():
    devices=_adapter().getBondedDevices().iterator()
    out=[]
    while devices.hasNext():
        d=devices.next()
        out.append((str(d.getAddress()),str(d.getName() or 'Dispositivo Bluetooth')))
    return sorted(out, key=lambda x:(x[1].casefold(),x[0]))

def impostazioni_android():
    # Android avvia la propria UI, che gestisce nuova associazione e attivazione.
    app=_java('android.app.ActivityThread').currentApplication()
    if app is None:
        raise RuntimeError('Aprire manualmente Impostazioni Android > Bluetooth.')
    intent=_java('android.content.Intent')('android.settings.BLUETOOTH_SETTINGS')
    intent.addFlags(0x10000000) # FLAG_ACTIVITY_NEW_TASK
    app.startActivity(intent)

class Stampante:
    def __init__(self):
        self.address=None
        self.name=None
        self._lock=threading.Lock()

    def reset(self):
        self.address=self.name=None

    def invia(self, payload, address=None):
        target=address or self.address
        if not target:
            raise RuntimeError('Nessuna stampante selezionata: configurarla dalla rilevazione.')
        if not self._lock.acquire(blocking=False):
            raise RuntimeError('Stampa già in corso.')
        sock=None
        timer=None
        expired=threading.Event()
        try:
            a=_adapter()
            device=a.getRemoteDevice(target)
            if device.getBondState()!=12:
                raise RuntimeError('Stampante non associata. Accoppiarla nelle impostazioni Android.')
            uuid=_java('java.util.UUID').fromString(SPP_UUID)
            sock=device.createRfcommSocketToServiceRecord(uuid)
            def timeout():
                expired.set()
                try: sock.close()
                except Exception: pass
                finally:
                    try:
                        from jnius import detach
                        detach()
                    except Exception: pass
            timer=threading.Timer(20,timeout)
            timer.daemon=True
            timer.start()
            sock.connect()
            stream=sock.getOutputStream()
            # Risveglio CMP-20II in power-save, poi invio a blocchi.
            stream.write(0)
            stream.flush()
            time.sleep(.25)
            for i in range(0,len(payload),512):
                # JNI byte[]: valori signed, nessun problema con byte > 127.
                chunk=[b if b<128 else b-256 for b in payload[i:i+512]]
                stream.write(chunk)
            stream.flush()
            time.sleep(.3)
            if expired.is_set():
                raise RuntimeError('Tempo di stampa scaduto; controllare la carta prima di riprovare.')
        except Exception as exc:
            if expired.is_set():
                raise RuntimeError('Timeout Bluetooth: controllare la stampante prima di riprovare.') from exc
            raise
        finally:
            if timer: timer.cancel()
            if sock:
                try: sock.close()
                except Exception: pass
            self._lock.release()
