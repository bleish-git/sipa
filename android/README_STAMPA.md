# SIPAdroid 0.3.0 — stampa termica degli spuntisti

## Aggiornamento

La versione desktop resta SIPA 0.72. Sostituire il progetto Android con la
cartella `android` del pacchetto aggiornato. Non sovrascrivere la memoria
privata dell'app sul tablet e non disinstallare la versione precedente senza
prima esportare e importare gli esiti pendenti e salvare eventuali dati locali.

Dalla cartella android, nell'ambiente Python di sviluppo Flet (Linux/Windows):

    python -m pip install flet==0.86.5 flet-cli==0.86.5 flet-permission-handler==0.86.5 pillow==12.2.0
    python -m unittest discover -s tests -v
    flet build apk

Usare la stessa firma Android della precedente APK, stesso package
`it.bleish.sipapresenze`, e versionCode almeno pari al precedente (se la
vostra procedura lo imposta, incrementarlo). Non cancellare i dati app.
Pyjnius viene incluso nella build tramite [tool.flet.android]. Non serve
installarlo sul PC per i test. Aggiunte le autorizzazioni BLUETOOTH (Android
fino a 11) e BLUETOOTH_CONNECT (da Android 12); le nuove associazioni sono
gestite dalle impostazioni Android, senza scansione diretta in SIPAdroid.

## Primo utilizzo

1. Menu > Dati ente e stampa: inserire denominazione, ufficio, intestatario,
   IBAN ufficiale verificato, causale e logo. Il modello supporta
   {nominativo}, {nome}, {cognome}, {data_presenza}, {mercato}, {luogo}.
   Il logo viene ridimensionato e reso monocromatico. I dati sono persistenti
   sul singolo tablet; non sono sincronizzati con le altre postazioni.
2. Associare la Citizen nelle impostazioni Bluetooth Android. Impostarla in
   emulazione ESC/POS, non CPCL. Accenderla.
3. Importare/riprendere la rilevazione, premere Apri rilevazione. Premere
   Aggiorna dispositivi associati, scegliere il dispositivo per nome e MAC,
   Connetti e stampa prova; controllare testo e logo se configurato. Premere
   Prova riuscita: usa questa stampante. Oppure Prosegui senza stampante.
4. Gestione spuntisti: il filtro Solo presenti nella rilevazione è inizialmente
   disattivato. Registrare la presenza salvando, poi premere Stampa prestampato
   nella scheda della presenza corrente. Confermare materialmente la stampa e
   la consegna; in caso contrario premere No / annulla.
5. Le date di consegna sono esportate nel normale JSON v3, con i campi
   preesistenti. Ristampe non cambiano la data già registrata. Per evitare
   richieste fuorvianti non si stampa un nuovo promemoria se esistono versamenti.
   Nessun versamento viene creato dalla stampa.

## Collaudo su tablet (da eseguire prima dell'uso operativo)
- Avviare senza stampante, verificare la consegna cartacea manuale.
- Selezionare stampante A, stampare prova; chiudere/riprendere l'app e usare B.
- Provare stampante spenta, Bluetooth disabilitato, permesso negato e carta
  terminata. La presenza deve restare e la consegna non deve cambiare.
- Stampare un nome con accenti, logo, importo e IBAN completo. Verificare che
  il testo non vada oltre la larghezza utile; la codepage è CP858 Citizen (9).
- Confermare la stampa e verificare la data; ristampare e verificare che
  resti invariata. Esportare e importare in SIPA desktop 0.72.
- Controllare che la scelta di proseguire senza stampante non blocchi
  rilevazioni e versamenti già esistenti.

## Limiti

Non è stato collaudato il firmware fisico della CMP-20II BT, né compilato
l'APK nell'ambiente di preparazione. I test automatizzati esercitano la
formattazione ESC/POS, la configurazione locale, i controlli Flet Python,
la scelta simulata della stampante e il flusso di conferma/consegna/JSON.
Non attestano la comunicazione radio. Il socket SPP viene aperto per ogni
stampa, chiuso dopo l'invio; niente reinvio automatico dopo errore, per
evitare duplicati. La scelta resta in memoria per la sessione operativa.
Il trasferimento dati non attesta l'effettiva uscita della carta, dunque
serve conferma operatore. Non è integrato PagoPA: il modulo separato può
essere esteso quando saranno definiti gli identificativi ufficiali.
