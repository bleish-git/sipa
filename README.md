## SIPA — Sistema Informativo Polizia Amministrativa 

**Versione 0.76.4** · Applicazione desktop in Python per la gestione delle attività di polizia amministrativa.

[Repository GitHub — bleish-git/sipa](https://github.com/bleish-git/sipa) · **Licenza MIT**

**Work in progress**

## Panoramica

SIPA (Sistema Informativo Polizia Amministrativa) è un’applicazione desktop pensata per supportare le attività amministrative e di controllo degli uffici.
Il sistema prevede accessi con ruoli e autorizzazioni differenziati, tracciamento delle operazioni e strumenti per il backup e l’aggiornamento. Può utilizzare SQLite per installazioni locali o PostgreSQL per una base dati centralizzata.
Il progetto è sviluppato in Python con interfaccia Flet ed è organizzato in moduli, per consentire l’introduzione progressiva di nuove funzioni e l’evoluzione delle procedure operative.

## Funzionalità disponibili

Generali:
- **Autenticazione e utenti:** 
- **Ruoli e autorizzazioni:** quattro ruoli (`admin`, `responsabile`, `operatore`, `consultazione`), permessi granulari 
- **Audit:** registrazione di accessi e operazioni amministrative, con catena HMAC-SHA256 e chiave separata; verifica da terminale.
- **Amministrazione database:** configurazione SQLite/PostgreSQL, controllo della revisione Alembic e aggiornamento esplicito dello schema con backup preventivo.
- **Backup SQLite e PostgreSQL:** 

Specifiche:
- **Gestione presenze Mercatino**
- **Gestione anagrafica attività economiche**

Alcune voci di navigazione non sono implementate e sono in corso di programmazione

## Requisiti

- Python 3 e ambiente virtuale `venv`.
- Dipendenze indicate in `requirements.txt`: Flet, SQLAlchemy, Alembic e `psycopg` per PostgreSQL o altro per SQLite.
- Linux Mint/Linux per i comandi qui riportati. Per Windows cambiano i comandi di attivazione dell'ambiente virtuale.
- Per i backup PostgreSQL: `pg_dump` nel `PATH`; per il ripristino PostgreSQL: anche `psql`. Il dump in testo è destinato a PostgreSQL.

## Installazione e comandi operativi

### 1. Installare dipendenze e ambiente Python

Aprire il terminale nella directory del progetto (adattare il percorso):

```bash
cd /home/bleish/Scrivania/sipa
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Per produrre le stampe PDF è necessaria anche la dipendenza `reportlab`, installata da `requirements.txt`. Per le sessioni successive è sufficiente riattivare l'ambiente con `source .venv/bin/activate`.

### 2. Prima configurazione grafica o da terminale

Con `python main.py`, se `sipa_database.json` è già presente SIPA si avvia normalmente, dopo il controllo della versione dello schema. Se il file manca si apre automaticamente la **configurazione guidata grafica**.

La procedura chiede prima username e password amministrativi, poi consente di scegliere:

- **Crea nuovo database:** crea lo schema in un file SQLite nuovo, oppure su un database PostgreSQL predisposto e vuoto; crea il primo amministratore (password di almeno 8 caratteri con almeno una lettera e un numero).
- **Collega database esistente:** controlla connessione, tabelle e colonne richieste, revisione Alembic, presenza degli utenti e credenziali di un account amministratore già presente. Il controllo è in sola lettura: nessuna migrazione, scrittura o creazione di utenti. Uno schema incompatibile viene rifiutato.

È possibile configurare **SQLite** oppure **PostgreSQL**. Per SQLite viene mostrato un avviso sull'uso concorrente; per PostgreSQL la password tecnica è richiesta nella procedura guidata e salvata in Keyring dopo la verifica.

Alla conclusione della configurazione, chiudere la finestra e **riavviare SIPA**.

La stessa procedura è disponibile da terminale senza interfaccia grafica:

```bash
python main.py --init-admin
```

**Secondo PC:** installare SIPA, eseguire `python main.py`, selezionare **Collega database esistente**, inserire i parametri e autenticarsi con un amministratore già registrato. Se il database ha registrazioni audit, fornire anche la chiave `.sipa_audit_key` originale tramite percorso locale sicuro: la procedura ne verifica la corrispondenza senza cambiare il database e ne conserva una copia protetta nella cartella SIPA. Non creare una nuova chiave per un archivio già utilizzato. Non scegliere «Crea nuovo» e non effettuare migrazioni su ogni client.

**Installazione già funzionante:** conservando `sipa_database.json` SIPA non avvia la procedura iniziale; nessuna reinizializzazione è richiesta.

### 3. Comandi amministrativi da terminale (`cli.py`)

Eseguire i comandi dalla directory SIPA, con l'ambiente virtuale attivo e, per le operazioni di manutenzione, con l'applicazione chiusa.

| Comando | Funzione |
|---|---|
| `python cli.py db-version` | Visualizza la revisione del database e quella richiesta dal programma. |
| `python cli.py upgrade-db --backup-dir ~/BackupSIPA` | Aggiorna esplicitamente lo schema alla revisione corrente; se serve una migrazione, crea e verifica prima un backup. |
| `python cli.py verify-audit` | Verifica la catena degli eventi di audit. |
| `python cli.py backup ~/BackupSIPA` | SQLite: `.db`; PostgreSQL: `.sql` in testo, con manifest SHA256 e chiave audit. |
| `python cli.py inspect-backup /percorso/backup.db` | Verifica il backup e confronta la sua struttura con quella del database attuale. |
| `python cli.py restore /percorso/backup.db --confirm 'RIPRISTINA SIPA'` | Ripristina SQLite solo con DB e chiave correnti archiviati e assenti dalla destinazione. |
| `python cli.py restore /percorso/backup.sql --confirm 'RIPRISTINA SIPA'` | Ripristina PostgreSQL esclusivamente su un database PostgreSQL VUOTO, configurato come destinazione, con SIPA chiuso. |

### Aggiornamenti dello schema con Alembic

La revisione attualmente prevista dal programma è **`0011_tipo_provvedimento`**. I file delle migrazioni sono conservati in `migrations/versions/` e **devono accompagnare il codice** nelle installazioni e negli aggiornamenti.

```bash
python cli.py db-version
python cli.py upgrade-db --backup-dir ~/BackupSIPA
python cli.py db-version
```

Se lo schema è già aggiornato, `upgrade-db` non applica migrazioni e non crea un nuovo backup. Se invece è necessario aggiornare, il backup preventivo viene eseguito prima delle modifiche. Per SQLite la copia comprende database e, se disponibile, chiave audit; per PostgreSQL l'aggiornamento utilizza `pg_dump` in formato personalizzato.

**Nota:** una migrazione modifica la struttura dei dati, non trasferisce automaticamente i record da SQLite a PostgreSQL. Il ripristino di un backup con schema precedente può richiedere un successivo aggiornamento Alembic.

### Backup e ripristino SQLite

Il backup manuale produce un file `.db`, un manifest `.json` con checksum SHA256 e, quando presente, un file `.auditkey`. Conservare i file insieme, in un luogo protetto e preferibilmente su un supporto diverso da quello del database principale.

Il ripristino **non sovrascrive** automaticamente il database in uso. Chiudere SIPA, archiviare in un luogo sicuro il database corrente e la sua chiave audit, verificare il backup e soltanto dopo lanciare il comando `restore`. Evitare operazioni concorrenti da altre postazioni.

## Impostazioni del database

La sezione **Amministrazione → Configura database** mostra il motore scelto (non modificabile), richiede le credenziali di un amministratore del database di destinazione e verifica connessione, tabelle, colonne, revisione ESATTA, utenti e audit senza modificare il database prima di salvare la configurazione locale. Il riavvio è obbligatorio. Il modulo di configurazione è **`db_settings.py`**; il file delle impostazioni è **`sipa_database.json`** nella directory SIPA. Ogni postazione mantiene la propria configurazione locale.

**SQLite:** percorso del file `.db`. È la configurazione predefinita, adatta all'uso locale. Non utilizzare un file SQLite condiviso via SMB come database concorrente per più client.

**PostgreSQL:** host, porta (predefinita `5432`), nome del database, utente e modalità TLS (`require`, `verify-ca`, `verify-full` consigliati). La password viene recuperata dal portafoglio di sistema e non scritta nel JSON.

In Linux con un portafoglio di sistema configurato e sbloccato, avviare normalmente `python main.py`. Per registrare o aggiornare la password PostgreSQL tramite terminale usare `python cli.py --set-db-password`.

**La selezione del motore non importa né converte i dati esistenti.** Prima di usare PostgreSQL con dati operativi, verificare connettività, certificati TLS, permessi, backup, ripristino e compatibilità delle migrazioni.

## Avvio dell'applicazione

Dopo la configurazione e gli eventuali aggiornamenti:

```bash
cd /home/bleish/Scrivania/sipa
source .venv/bin/activate
python main.py
```

Accedere con l'account amministratore creato durante la prima inizializzazione. Se SIPA segnala che la revisione del database non è aggiornata, chiudere il programma ed eseguire `python cli.py upgrade-db --backup-dir ~/BackupSIPA` prima di riprovare.

## Distribuzione su Windows

Per predisporre una build Windows, installare le dipendenze su una macchina Windows e consultare la documentazione della versione Flet installata per il comando `flet build windows`. Prima della distribuzione verificare i percorsi di configurazione, le dipendenze e l'accesso al database.

## Sicurezza e gestione operativa

- La catena audit è **tamper-evident**, non un archivio immutabile (WORM): chi controlla database e chiave può teoricamente ricostruirla. Per una protezione più forte occorrono conservazione esterna, privilegi separati e monitoraggio.
- Limitare l'accesso ai file `sipa_database.json`, `.sipa_audit_key`, al database e ai backup; proteggere i segreti e non inserirli nel repository Git.
- Il backup SQLite riguarda il database e la chiave audit; eventuali documenti o allegati conservati esternamente richiedono un piano di backup separato.
- Il confronto del backup riguarda principalmente la struttura delle tabelle e delle colonne, non le differenze tra singoli record.
- Per l'utilizzo da più postazioni occorre definire e collaudare un'architettura centralizzata con autorizzazioni lato server, gestione delle sessioni, protezione TLS, controlli sugli accessi e procedure di disaster recovery.
- Pianificare backup periodici, conservazione delle copie e prove effettive di ripristino: il solo checksum non garantisce la recuperabilità dell'intero sistema.

## Licenza, copyright e contatti

**© 2026 [bleish](https://github.com/bleish-git/sipa)** — SIPA, Sistema Informativo Polizia Amministrativa.

Il codice del progetto è distribuito secondo la **licenza MIT**, riportata nel file [`LICENSE`](LICENSE). La licenza permette uso, modifica e redistribuzione, anche commerciale, purché siano mantenuti gli avvisi di copyright e di licenza previsti dal testo MIT. Le dipendenze di terze parti restano soggette alle rispettive licenze.

Repository ufficiale: **https://github.com/bleish-git/sipa**.

**Contatto dell’autore:** `bleish [at] gmail [dot] com` (sostituire `[at]` con `@` e `[dot]` con `.`). 
L’avviso di copyright e il testo della licenza MIT nel file `LICENSE` devono rimanere integri nelle redistribuzioni; l’indirizzo email qui indicato non modifica i termini della licenza.
## SIPA 0.71 / SIPAdroid 0.2.1 — Spondisti

Prima di aggiornare il database effettuare un backup con gli strumenti SIPA.
La revisione richiesta è `0009_spondisti` (migrazione additiva da 0008).
Eseguire `python cli.py upgrade-db --backup-dir ~/BackupSIPA` e verificare
con `python cli.py db-version`. Aggiornare tutte le postazioni prima dell'uso.

- Desktop: Mercatino → Gestione spondisti. Anagrafica, storico, presenze,
  consegna prestampato e versamenti anche parziali. Importo proposto 24 euro.
- Esportare l'elenco della rilevazione sul tablet: il JSON v2 include l'archivio
  spondisti e lo storico. Il nuovo lettore supporta anche i JSON v1.
- Android: dalla rilevazione aprire Spondisti, deselezionare “Solo presenti
  nella rilevazione” per cercare tutto l'archivio o creare un nuovo soggetto.
  Aprire una scheda e registrare la presenza o modificare una presenza storica.
  I versamenti si aggiungono dalla relativa presenza. Tornare alle presenze
  ordinarie ed esportare normalmente gli esiti.
- Desktop: Mercatino → Gestisci bozze → importazione Android. Le modifiche
  spondisti e la bozza ordinaria sono salvate nella stessa transazione.
  Importare prima di confermare la rilevazione ordinaria.
- Il tablet conserva i dati nell'archivio SQLite privato; le modifiche locali
  restano in attesa finché un elenco Desktop successivo contiene gli stessi
  record. Non reimportare vecchi esiti dopo modifiche più recenti: non è
  implementata la risoluzione dei conflitti. Usare un tablet alla volta.
- I file JSON contengono dati personali non cifrati; trasferirli solo con
  strumenti autorizzati e custodire il dispositivo. SHA-256 non autentica.
- Non sono implementati pagamenti cumulativi, foto ricevute, verifica
  contabile, avvisi per arretrati, prospetti PDF dedicati o sincronizzazione LAN.
- APK: ricostruire dal progetto `android` con la procedura Flet già in uso.

### Correzioni SIPA 0.71 / SIPAdroid 0.2.1
- Aggiornamento immediato delle checkbox; presenze spondisti in rosso se non saldate, verde se saldate.
- Desktop: eliminazione definitiva delle sole anagrafiche senza presenze (e quindi senza versamenti), con conferma, permesso mercatino.update e audit.
- Prima di eliminare, importare eventuali esiti pendenti dal tablet; poi esportare e importare un elenco aggiornato. Un vecchio delta Android può ricreare un'anagrafica eliminata: non è prevista una lista di cancellazioni persistente.
- Nessuna nuova migrazione: revisione 0009_spondisti.

### SIPA 0.72 / SIPAdroid 0.2.2
Modifica/eliminazione versamenti; modifica/eliminazione presenze senza versamenti; filtro anno AND ricerca; report PDF Desktop. Protocollo JSON v3, lettura v1/v2. Aggiornare entrambi i programmi prima dello scambio. Nessuna migrazione DB. Evitare importazioni di file vecchi dopo modifiche più recenti.

### SIPAdroid 0.3.0 (SIPA desktop resta 0.72)
- Terminologia Android: spuntisti. Il filtro "Solo presenti nella rilevazione"
  parte deselezionato. Nessuna modifica a SQLite esistente, chiavi JSON v3,
  schema PostgreSQL, codice Desktop o migrazioni.
- Menu Dati ente e stampa: denominazione, ufficio, beneficiario, IBAN italiano
  (MOD 97), modello causale, logo PNG/JPEG e testo finale. Configurazione
  permanente per tablet, in storage privato Flet, senza collegamento al server.
- Aprendo una rilevazione, selezionare una stampante Bluetooth Classic associata,
  fare una prova e confermare la riuscita oppure proseguire senza stampante.
  Si può cambiare dispositivo durante il servizio.
- Registrare prima la presenza, poi Stampa prestampato dalla scheda dello
  spuntista. Confermare che la stampa è riuscita e il documento è stato
  consegnato: viene registrata la data effettiva di consegna nel campo esistente.
  La ristampa mantiene la data originale. Consegna manuale sempre disponibile
  secondo le regole già presenti; non si genera richiesta di pagamento per
  presenze con versamenti registrati.
- Supporto iniziale ESC/POS per carta 58 mm / 384 dot / 32 caratteri, collegamento
  RFCOMM SPP. Nessuna stampa automatica su dispositivi non selezionati.
- Consultare android/README_STAMPA.md per compilazione, configurazione,
  collaudo, limiti e test. Nessun aggiornamento dello schema DB richiesto.

## Aggiornamento 0.73 — Attività economiche

SIPAdroid rimane 0.3.2. Prima di aggiornare chiudere SIPA su tutte le postazioni,
effettuare un backup verificato del DB e conservare la chiave audit.
Sovrascrivere i soli file applicativi (non i file di configurazione o dati).
Da una sola postazione con credenziali autorizzate alle migrazioni:

    python cli.py db-version
    python cli.py upgrade-db --backup-dir ~/BackupSIPA
    python cli.py db-version

La revisione attesa è `0010_attivita_provvedimenti`. Aggiornare tutte le
postazioni prima di riaprire SIPA. Il comando upgrade esegue il proprio backup
preventivo: non saltare gli ulteriori backup di sicurezza.

- I fascicoli nuovi hanno formato AAAA.NNN (001–999); il numero proposto è
  modificabile e il vincolo univoco impedisce collisioni anche tra postazioni.
  In caso di conflitto, ricalcolare il numero o sceglierne un altro. Il contatore
  annuale non arretra dopo la modifica di un numero già assegnato.
- I fascicoli preesistenti non vuoti sono conservati anche se usano un formato
  diverso. I valori vuoti ricevono un progressivo dell’anno della migrazione.
  Eventuali duplicati non vuoti bloccano la migrazione prima delle modifiche:
  correggerli verificando i fascicoli reali, poi ripetere l’aggiornamento.
- P. IVA/C.F. facoltativo e ricercabile; non univoco per consentire più sedi.
- Il pulsante “Provvedimenti e allegati” apre lo storico dal più recente.
  Salvare prima il fascicolo, poi la pratica, infine caricare gli allegati.
  Il clic sul nome di un allegato permette di salvarlo sul PC e aprirlo con
  l’applicazione appropriata. Limite 20 MiB per file; gli allegati sono nel DB.
- Una sospensione incide sullo stato solo nell’intervallo indicato e se
  non è marcata Non attivo. Cessazione e inizio futuro hanno precedenza.
  Gli intervalli esistenti vengono trasferiti; le colonne precedenti e le
  note sono conservate come dati storici. Non modificare direttamente quelle
  colonne per gestire nuove sospensioni.
- Conservare lo storico: le pratiche sono modificabili, non cancellabili
  dall’interfaccia. I tipi di pratica sono un elenco predefinito.
- PDF: numero fascicolo, denominazione e P. IVA/C.F., indirizzo, stato,
  descrizione; la stampa segue i filtri impostati.

Più sedi: per ora un’attività/fascicolo per sede operativa, con la stessa
P. IVA/C.F. eventualmente ripetuta. In futuro separare l’anagrafica impresa
dalle unità locali, mantenendo fascicoli e provvedimenti per sede.

Test automatici su un database SQLite temporaneo:
`python tests/test_attivita_073.py -v`.

## Aggiornamento 0.74 — scheda attività e tipologie dei provvedimenti

SIPAdroid rimane 0.3.2. L'aggiornamento incrementale è destinato a SIPA 0.73.
Chiudere le postazioni, effettuare un backup verificato incluso l'audit e
applicare la migrazione da una sola postazione con credenziali autorizzate.

    python cli.py db-version
    python cli.py upgrade-db --backup-dir ~/BackupSIPA
    python cli.py db-version

La revisione attesa è `0011_tipo_provvedimento`. Il catalogo è inizializzato
con tutte le tipologie 0.73, conservando provvedimenti, allegati e note.
La gestione del catalogo richiede il permesso di modifica attività.
La rinomina si propaga ai provvedimenti; non si può eliminare una tipologia
in uso o alterarne la natura sospensiva mentre è utilizzata. La natura
sospensiva è configurabile indipendentemente dal nome.

La ricerca testuale usa Unicode casefold (OR tra parole e campi, minimo 3
caratteri) in modo uniforme su SQLite e PostgreSQL. Il filtro rimane
applicativo: per registri molto grandi valutare un indice di ricerca dedicato.

Il pulsante Stampa scheda nell'elenco e nel dettaglio esporta gli stessi
dati registrati: scheda A4 verticale, storico completo e nomi degli allegati
(non incorpora i file). Salvare le modifiche prima di stampare.
Gli errori e i comandi sono in testa alla maschera; Ricalcola fascicolo
compare solo nell'inserimento. Il riepilogo Provvedimenti è di sola lettura
e si aggiorna alla chiusura dello storico. Le vecchie note manuali vengono
mostrate separatamente come archivio di sola lettura, senza sovrascriverle.

Test SQLite: `python -m unittest discover -s tests -p 'test_attivita_*.py' -v`.

## Aggiornamento 0.75 — controlli fiscali, similitudini e fascicolo PDF

Nessuna nuova migrazione: la revisione rimane `0011_tipo_provvedimento`.
L'aggiornamento incrementale è destinato alla 0.74. Chiudere SIPA, copiare
i file e aggiornare le dipendenze nell'ambiente virtuale:

    python -m pip install -r requirements.txt
    python cli.py db-version
    python main.py

Il campo Provvedimenti è più largo e usa caratteri ridotti ed elenco puntato.
Denominazione e P. IVA/C.F. sono normalizzati in maiuscolo durante la
digitazione e al salvataggio. Gli identificativi fiscali italiani di 11 cifre
sono verificati con il checksum numerico comune a P. IVA e C.F. numerico
(comprese le persone giuridiche); non sono distinguibili dal solo formato.
I C.F. personali a 16 caratteri sono verificati per struttura, data
codificata, omocodia e carattere di controllo. Il controllo è formale,
offline: non verifica l'attribuzione reale o l'attività di una partita IVA.
Campo facoltativo; nuovi identificativi non validi o modifiche non valide
sono rifiutati. Un identificativo storico non valido, se non modificato,
può essere conservato con esplicito avviso nell'interfaccia.

Prima del salvataggio, se ci sono corrispondenze, il programma mostra
fascicolo, denominazione, titolare e motivazione; esclude il fascicolo in
modifica. Identificativo coincidente e nome/titolare simili non bloccano
il salvataggio: l'operatore sceglie se correggere o confermare. La ricerca di
similitudine è euristica (normalizzazione Unicode, punteggi soglia 0,82
per l'attività e 0,84 per il titolare; non rappresenta una certezza).

I report desktop non hanno più il prefisso SIPA nel titolo. La scheda A4
dispone i campi brevi in colonne, omette le sezioni vuote e concatena in
coda gli allegati in ordine di provvedimento, con segnalibri.
PDF, immagini comuni e testi TXT/CSV/LOG sono gestiti direttamente.
Per Word/Excel/PowerPoint/ODF/RTF serve LibreOffice installato sul PC.
Formati non convertibili (es. P7M), PDF protetti o file corrotti causano un
avviso: non viene creato un fascicolo incompleto e il PDF eventualmente
preesistente non viene sovrascritto. Per tali file fornire una copia PDF.
Gli allegati originali restano immutati nel DB; il fascicolo risultante
non conserva il valore di eventuali firme digitali dei singoli file.

Test: `python -m unittest discover -s tests -p 'test_attivita_*.py' -v`.

## Aggiornamento 0.76 — attività commerciali e filtro anno

Nessuna nuova migrazione: revisione `0011_tipo_provvedimento`; SIPAdroid
rimane 0.3.2. L'aggiornamento incrementale è destinato alla 0.75.

- Etichette dell'interfaccia e dei report: attività commerciali. Tabelle,
  permessi e dati mantengono i nomi tecnici esistenti.
- Il filtro Anno fascicolo (Tutti per impostazione iniziale) opera in AND
  con stato e ricerca testuale; il PDF riproduce le righe realmente
  visualizzate e indica l'anno. Riconosce i numeri AAAA.NNN e N/AAAA,
  oltre ai riferimenti manuali con un anno esplicito in tali posizioni.
  I riferimenti senza anno identificabile compaiono solo con Tutti.
- Numerazione proposta: N/AAAA senza zeri iniziali, progressiva nell'anno
  corrente, considerando i numeri esistenti di entrambi i formati e il
  contatore. Il numero rimane obbligatorio e univoco ma il formato è libero.
  Non vengono rinumerati i fascicoli preesistenti; i due formati numerici
  equivalenti non possono essere attribuiti a due attività differenti.
- Stato Cessata se la data di cessazione è raggiunta o se è presente un
  protocollo di cessazione non vuoto in assenza della data di cessazione;
  se la data è futura, resta lo stato ordinario anche con protocollo valorizzato (0.76.1);
  rimuovendo entrambi i presupposti lo stato viene ricalcolato.
- Password nuove o modificate: almeno 8 caratteri, almeno una lettera e un
  numero, lunghezza maggiore consentita; password esistenti, hash e
  autenticazione invariati. Per le postazioni di ufficio è preferibile
  usare password più lunghe. La stessa regola vale per primo amministratore,
  creazione utenti, reset e modifica.

### Correzione 0.76.2

La stampa elenco non richiede un anno: il filtro vuoto o Tutti include qualsiasi anno, mantenendo ricerca e stato.


## Credenziali PostgreSQL in Keyring (v0.76.3)

La password tecnica PostgreSQL è custodita nel portafoglio del sistema operativo: Windows Credential Manager su Windows e Secret Service (es. GNOME Keyring) su Linux. Non viene salvata in `sipa_database.json` e non viene letta dalla variabile `SIPA_PG_PASSWORD`. Ogni postazione/utente OS ha un portafoglio locale: la configurazione delle credenziali va eseguita su ciascuna postazione.

- Prima configurazione: inserire la password PostgreSQL nella procedura guidata; viene salvata soltanto dopo una verifica positiva.
- Installazioni già configurate: al primo avvio, in mancanza di credenziale Keyring, SIPA apre una schermata di richiesta password, la verifica e la salva. Riavviare successivamente SIPA.
- Per configurare una password dal terminale: `python cli.py --set-db-password`; non passarla come argomento CLI. Questa operazione è disponibile anche per le configurazioni `--target-config`.
- Linux Mint: installare un servizio Secret Service, ad esempio `gnome-keyring`, e utilizzare una sessione grafica con portafoglio sbloccato. SIPA non usa fallback su file di testo.
- Le procedure `pg_dump` e `psql` ricevono `PGPASSWORD` esclusivamente nell'ambiente del processo figlio; non è una configurazione persistente, né viene salvata su disco.
- Se è stato fatto uso di variabili d'ambiente o script con password in chiaro, rimuoverli manualmente dopo la migrazione riuscita. Non cambiare la password del server senza prima predisporre l'aggiornamento delle postazioni.

Non sono previste migrazioni Alembic per questo aggiornamento.

## Notifiche stampa (0.76.4)

Negli avvisi di creazione dei report desktop PDF e Word, il percorso del documento è cliccabile per 15 secondi. Il comando Apri usa il visualizzatore predefinito del sistema; gli eventuali errori di apertura non annullano l'esportazione. Non richiede migrazioni né nuove dipendenze.
Ripristinata anche la regola delle password SIPA richiesta nella 0.76 (minimo 8 caratteri, almeno una lettera e un numero), rimasta non allineata nella 0.76.3. La gestione delle credenziali PostgreSQL tramite Keyring è invariata.
