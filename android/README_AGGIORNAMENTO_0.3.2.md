# SIPAdroid 0.3.2

Base: sipa(2).zip (SIPAdroid 0.3.1). Il pacchetto contiene i sorgenti completi
della cartella android, incluse le correzioni OCR CIE e Bluetooth precedenti.
SIPA desktop 0.72, schema DB e protocollo JSON v3 non cambiano.

## Installazione
Estrarre lo ZIP nella radice di SIPA, sovrascrivendo la cartella android
(eseguire prima un backup degli eventuali sorgenti modificati localmente).
Dalla cartella android, nell'ambiente Flet già utilizzato:

    python -m unittest discover -s tests -v
    flet build apk

Installare l'APK con stessa firma e package it.bleish.sipapresenze; incrementare
il versionCode se impostato manualmente. Non disinstallare l'app o cancellare
i dati. Prima dell'aggiornamento esportare eventuali esiti pendenti.

## Flusso
- Menu > Impostazioni > Stampante Bluetooth / Prova lettore CIE / Dati ente e stampa.
- Stampante: associazione Bluetooth Android, prova di stampa e conferma.
  Il nome e MAC vengono salvati localmente; non viene salvata una connessione
  Bluetooth aperta. Indietro non modifica la scelta; Rimuovi stampante salvata
  elimina soltanto la preferenza SIPAdroid.
- Apri rilevazione entra direttamente nelle presenze.
- Nuovo / Modifica spuntista: se manca la stampante, compare un avviso con
  il pulsante Configura stampante Bluetooth. Si può ignorarlo, compilare e
  salvare senza stampante. La configurazione si apre sopra il modulo.
- Cambia stampante nelle presenze resta disponibile. Se si tenta di stampare
  senza stampante, si può configurarla e poi premere nuovamente Stampa.
- Una stampante salvata ma non raggiungibile non blocca accesso e rilevazione:
  l'errore viene mostrato solo quando si tenta la stampa. Nessuna ristampa
  automatica. Verificare sempre la carta prima di confermare la consegna.

## Test
29 test Python superati (Flet 0.86.5); test simulati di navigazione, persistenza,
OCR, stampa, anagrafica e scambio dati. APK non compilato in questo ambiente;
resta necessario verificare permessi, connessione e prova fisica sul tablet.
