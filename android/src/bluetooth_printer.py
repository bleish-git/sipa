"""Android Bluetooth Classic RFCOMM / SPP. Nessun dato trasmesso in rete.
Il completamento del write NON certifica l'uscita della carta.
"""
import json
import os
import re
import threading
import time
from archivio_locale import _folder

SPP_UUID='00001101-0000-1000-8000-00805f9b34fb'

# Profilo prudenziale per CMP-20II BT. Le pause non rappresentano una
# conferma hardware di stampa, ma riducono il rischio di perdita di dati
# durante il risveglio, la trasmissione raster e la chiusura del socket.
WAKE_BYTES=8
WAKE_DELAY=0.8
CHUNK_SIZE=128
CHUNK_DELAY=0.045
DRAIN_DELAY=3.0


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
        self.config_error=None
        try:
            path=_folder()/'stampante_bluetooth.json'
            if path.exists():
                data=json.loads(path.read_text(encoding='utf-8'))
                self.address,self.name=self._valida(data['address'],data['name'])
        except Exception as exc:
            # Una configurazione non leggibile non impedisce la rilevazione.
            self.config_error='Configurazione stampante non leggibile: '+str(exc)

    @staticmethod
    def _valida(address,name):
        if not isinstance(address,str) or not re.fullmatch(r'([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}',address):
            raise ValueError('Indirizzo Bluetooth non valido.')
        if not isinstance(name,str) or not name.strip():
            raise ValueError('Nome stampante non valido.')
        return address.upper(),name.strip()

    def seleziona(self,address,name):
        address,name=self._valida(address,name)
        path=_folder()/'stampante_bluetooth.json'
        tmp=path.with_suffix('.tmp')
        with tmp.open('w',encoding='utf-8') as f:
            json.dump(dict(address=address,name=name),f,ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
        self.address,self.name=address,name
        self.config_error=None

    def reset(self):
        # Solo su richiesta esplicita: non all'apertura della rilevazione.
        (_folder()/'stampante_bluetooth.json').unlink(missing_ok=True)
        self.address=self.name=None
        self.config_error=None

    def invia(self, payload, address=None):
        target=address or self.address
        if not target:
            raise RuntimeError('Nessuna stampante selezionata: configurarla da Impostazioni > Stampante Bluetooth.')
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
            # Include le pause volontarie nel timeout, anche con loghi grandi.
            chunks=(len(payload)+CHUNK_SIZE-1)//CHUNK_SIZE
            timer=threading.Timer(35+chunks*CHUNK_DELAY+WAKE_DELAY+DRAIN_DELAY,timeout)
            timer.daemon=True
            timer.start()
            sock.connect()
            stream=sock.getOutputStream()
            # Il manuale CMP-20II richiede almeno 2 byte innocui:
            # in power-save l'inizio dei dati in ingresso puo' essere ignorato.
            wake=bytearray(WAKE_BYTES)
            stream.write(wake, 0, len(wake), pass_by_reference=False)
            stream.flush()
            time.sleep(WAKE_DELAY)
            for i in range(0,len(payload),CHUNK_SIZE):
                if expired.is_set():
                    raise RuntimeError('Tempo di stampa scaduto; controllare la carta prima di riprovare.')
                # Conserva i byte senza conversione signed; invia blocchi
                # piccoli e lascia tempo al firmware/radio di elaborarli.
                chunk=bytearray(payload[i:i+CHUNK_SIZE])
                stream.write(chunk, 0, len(chunk), pass_by_reference=False)
                stream.flush()
                time.sleep(CHUNK_DELAY)
            # flush locale non attesta la ricezione/elaborazione remota.
            # Lascia il collegamento aperto per drenare i dati residui.
            stream.flush()
            time.sleep(DRAIN_DELAY)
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
