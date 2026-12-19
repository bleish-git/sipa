# SIPAdroid 0.3.1 — lettore CIE (prima versione da collaudare)

Base: SIPAdroid 0.3.0 del pacchetto SIPA_0.72_SIPAdroid_0.3.0.zip.
Questo aggiornamento contiene **solo** file nuovi/modificati della cartella
android. Non sostituisce bluetooth_printer.py: conserva quindi anche la
correzione Bluetooth successiva del 19 dicembre. SIPA desktop e PostgreSQL
non devono essere aggiornati. Non cambiano lo schema dell'archivio locale,
il contratto JSON v3 né le funzioni stampa, presenze e versamenti.

## Aggiornamento

1. Prima della build, esportare le rilevazioni pendenti e preservare i dati
   locali del tablet. Estrarre lo ZIP nella radice SIPA, sovrascrivendo
   esclusivamente i file presenti nello ZIP. Se hai modificato main.py,
   spondisti_ui.py o pyproject.toml dopo la versione 0.3.0, integra le modifiche
   anziché sovrascriverle indiscriminatamente.
2. Dalla cartella android, attivare il consueto ambiente Python Flet:

       python -m pip install flet==0.86.5 flet-cli==0.86.5 flet-camera==0.86.5 flet-permission-handler==0.86.5 pillow==12.2.0
       python -m unittest discover -s tests -v
       flet build apk

   La build deve scaricare il plug-in Flutter google_mlkit_text_recognition
   0.15.1 e la libreria Android ML Kit Latin incorporata. Il progetto usa
   Pyjnius (già usato per Bluetooth). La nuova autorizzazione è CAMERA:
   il microfono non viene richiesto. Non serve un account Google per il
   riconoscimento locale. Le dipendenze devono essere accessibili in fase
   di build (non per l'OCR in campo).
3. Installare con lo stesso package it.bleish.sipapresenze e la stessa
   firma del precedente APK; incrementare il versionCode, se gestito
   manualmente. Non disinstallare l'app, non cancellarne i dati.

## Utilizzo operativo

Da SIPAdroid 0.3.2: Menu > Impostazioni > Prova lettore CIE > Avvia lettore CIE: consente di acquisire fronte e retro, visualizzare e
verificare i dati senza salvarli nell'archivio.

Rilevazione presenze > Spuntisti > Nuovo spuntista > Acquisisci da CIE:
- accordare il permesso fotocamera e usare la fotocamera posteriore;
- inquadrare tutta la carta, in orizzontale, ben illuminata, senza riflessi;
- Acquisisci fronte; girare la carta e Acquisisci retro;
- ripetere una delle acquisizioni se non soddisfacente;
- Verifica dati: controllare tutti i campi, in particolare eventuali
  incongruenze, codice fiscale e residenza attuale; completare a mano;
- spuntare la conferma e scegliere Usa dati;
- vengono precompilati esclusivamente nome, cognome, codice fiscale,
  comune e indirizzo, nei soli campi ancora vuoti. Partita IVA e note
  restano manuali. Segnalazione di CF duplicato nell'archivio locale;
  non è un vincolo univoco sul database;
- salvare l'anagrafica come prima. La scansione di per sé non salva nulla.

Numero CIE, comune e data di emissione vengono proposti nelle Note dopo conferma, preservando il testo già inserito. Data/luogo di nascita e scadenza sono disponibili solo in fase di revisione. Non si può desumere
automaticamente la P.IVA dalla CIE. L'indirizzo stampato può essere obsoleto.

## Riutilizzo in altri moduli

    from cie_ui import acquisisci_cie

    async def apri_lettore(e):
        await acquisisci_cie(page, permission, on_confirm=ricevi_dati)

    def ricevi_dati(dati):
        # dizionario con i campi FIELDS definiti in cie_parser.py.
        # Dire come usare i dati al chiamante: non c'è salvataggio implicito.
        pass

Il parametro permission è il servizio flet_permission_handler già
registrato in main.py. on_confirm è opzionale e viene invocato solo dopo
conferma dell'operatore. cie_parser.py è indipendente da Flet/Android/DB;
cie_ocr_android.py effettua OCR con ML Kit via JNI; cie_ui.py gestisce
permessi, acquisizione, cancellazione e revisione. dati_spuntista()
seleziona soltanto i cinque campi di destinazione.

## Dati e limiti

Il codice usa un singolo fotogramma JPEG dello stream Flet per ogni
acquisizione e lo elabora in memoria, senza invocare lo scatto con
creazione di file né utilizzare la galleria. La sorgente Flet 0.86.5
codifica i fotogrammi dello stream in memoria. L'OCR viene effettuato
sul dispositivo, con rotazioni alternative per correggere l'orientamento.
Non vengono scritti né inviati immagini o testo OCR in rete dal modulo.
ML Kit può comunque comunicare metriche tecniche secondo i propri termini.
Il parser usa etichette, posizioni, formato numero CIE e controllo MRZ TD1,
compreso il checksum composto; i dati anagrafici MRZ non hanno un
checksum individuale. Il parser verifica il carattere del CF quando
riconosciuto e segnala eventuali anomalie. La MRZ non attesta autenticità.
Non sono implementati NFC, barcode, verifica con ANPR, correzione prospettica
automatica o riconoscimento di altre tipologie di documento.
Il riconoscimento si basa sui layout CIE italiani; la precisione con
documenti reali, riflessi, font piccoli, layout e orientamenti differenti
va misurata sul dispositivo. Il comando Verifica dati blocca l'abbinamento
se i numeri fronte/MRZ validata sono discordanti. In caso di MRZ non leggibile
è possibile rivedere manualmente i dati OCR. Ogni dato proposto deve essere
controllato. Non è un sistema di identificazione certa del titolare.

## Test e collaudo

In ambiente Python con Flet 0.86.5: 12 test nuovi con dati sintetici
(parser, checksum, geometria, residenza, discordanza, flusso di conferma,
permesso negato, precompilazione senza salvataggio o sovrascritture)
e 4 test esistenti di stampa/JSON superati. Non sono stati compilati
né installati APK in questo ambiente; la fotocamera e JNI/ML Kit non
sono stati collaudati su Android reale. L'integrazione nativa è quindi
sperimentale fino al collaudo. In particolare verificare il caricamento
delle classi JNI nella build release e la risoluzione dei fotogrammi.

Collaudo consigliato:
- inizializzazione fotocamera, negazione permesso, annullamento, riapertura;
- carte campione (non usare documenti reali per screenshot/log da condividere),
  doppia lettura, riflessi, MRZ danneggiata, CIE scaduta, fronte e retro discordanti;
- modalità aereo con scansione offline;
- controllo assenza di fotografie in galleria e cartelle applicative;
- conferma, salvataggio nuovo spuntista, esportazione/importazione SIPA 0.72,
  stampa e versamenti, conservazione dei dati locali.
- In caso di errore di compilazione o JNI, condividere solo l'errore tecnico
  depurato da dati anagrafici. La creazione manuale rimane disponibile.

Prima dell'impiego operativo, concordare con il Comando e il DPO modalità
e finalità del trattamento, configurazione dei dispositivi e verifica dei dati.
