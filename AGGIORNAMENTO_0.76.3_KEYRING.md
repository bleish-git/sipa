# SIPA 0.76.3 — Memorizzazione credenziali PostgreSQL con Keyring

Questa versione deriva dall'archivio `sipa-main(3).zip` (versione 0.76.2) senza modificare le migrazioni Alembic o il modulo Android.

## Aggiornamento di una postazione configurata

1. Chiudere SIPA ed effettuare una copia della cartella applicativa e della configurazione, **compresa `.sipa_audit_key`**.
2. Installare le dipendenze nell'ambiente Python: `python -m pip install -r requirements.txt`.
3. Verificare che il portafoglio di sistema sia operativo: Credential Manager su Windows; Secret Service con GNOME Keyring o simile su Linux (sessione grafica sbloccata).
4. Avviare `python main.py`. Se Keyring non contiene la credenziale tecnica, SIPA chiede la password PostgreSQL. Verificarla, salvarla e riavviare.
5. In alternativa alla finestra, eseguire `python cli.py --set-db-password` con l'utente di sistema operativo che utilizzerà SIPA. Il comando verifica la connessione prima di salvare.
6. Rimuovere manualmente dalle configurazioni del sistema operativo e dagli script di avvio le precedenti assegnazioni di `SIPA_PG_PASSWORD`, **solo dopo** la prima connessione riuscita tramite Keyring.

## Nuova installazione

Il wizard grafico e la configurazione terminale richiedono la password tecnica PostgreSQL. La password viene verificata e salvata nel portafoglio di sistema; non nel file `sipa_database.json`. Le credenziali amministrative SIPA sono distinte da quelle tecniche PostgreSQL.

## Cambio di database o password

Da **Amministrazione → Configurazione database** inserire la nuova password tecnica nel relativo campo (lasciare vuoto se già presente per la medesima identità PostgreSQL). Il programma salva l'aggiornamento nel portafoglio dopo la verifica della connessione e del database di destinazione.

In caso di errore nell'accesso, eseguire `python cli.py --set-db-password` per sostituire la password archiviata; il comando chiede la password in modo non visibile a schermo.

## Note di sicurezza

- I backend Keyring non protetti e quelli sconosciuti vengono rifiutati; SIPA non effettua fallback verso un file di testo.
- Il portafoglio è **per utente del sistema operativo e per postazione**: configurare la credenziale su ogni computer che esegue SIPA.
- Le credenziali tecniche vengono comunque utilizzate in memoria per connettersi a PostgreSQL; Keyring non sostituisce le restrizioni sui privilegi del ruolo tecnico, TLS o la protezione degli endpoint.
- `pg_dump` e `psql` usano `PGPASSWORD` solamente nell'ambiente dei propri processi figli, non in configurazioni persistenti.
- `SIPA_TARGET_CONFIG` e `SIPA_TARGET_AUDIT_KEY` rimangono disponibili per la scelta del database target e della chiave audit; non contengono password.
- Per l'aggiornamento da 0.76.2 **non è richiesta alcuna migrazione dello schema del database**.

## Verifiche

- Test mirati Keyring (4): tutti superati, su backend simulato.
- Compilazione dei moduli Python: superata.
- Test legacy attività commerciali: alcuni test presenti nello ZIP 0.76.2 risultano non allineati al codice (ad esempio import `password_policy` mancante, regola password 8/12 caratteri, formato fascicolo). Non sono stati corretti né utilizzati come prova di regressione Keyring.
- Test live Windows Credential Manager, Linux Secret Service e PostgreSQL NAS: **da eseguire sulle postazioni reali**.
