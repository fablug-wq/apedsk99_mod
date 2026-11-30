# Handoff – APEDSK TERMINAL 1.2: dove siamo e cosa resta

Iniziato il 28 novembre 2026 con la 1.1, aggiornato fino al 30 novembre alle 14:40.

Il contesto generale (firmware, canale TI ⇄ Arduino, idee FTP) è in `claude/HANDOFF-idee-rete-FTP.md` (documento del Project su claude.ai, non nel repository); il riferimento tecnico in inglese è `docs/BBS-terminal.md` nel repository.

Si parla con Fabrizio in italiano; codice, commenti, documentazione e messaggi di commit sono in inglese.

---

## 1. Dove siamo

### Repository
- github.com/fablug-wq/apedsk99_mod, si lavora su **`main`**, ultimo commit **bd41b2b**.
- **Tag `12p-printer-only`** su b53e92a: la versione con la sola stampante, prima del terminale. L'ha creato Fabrizio insieme alla release.
- **Ramo `bbs-terminal`** (8d487ad): è già tutto in `main`. Fabrizio voleva cancellarlo e deve farlo lui da GitHub (Branches → cestino).
- **Limite della sessione:** il proxy risponde 403 al push di tag e alla cancellazione di rami; li fa Fabrizio. Il push dei rami funziona.
- **Altre sessioni** possono lavorare sullo stesso repository: prima del push, `git fetch origin main:refs/remotes/origin/main` e rebase.

### Storia recente
- 28/11: la 1.1 (lista con popup, PETSCII, Viewdata, XMODEM, 64 e 80 colonne); correzione del falso F18A (832da71); 40×27 e 40×25 COL in bitmap.
- 29/11:
  - font a 6 righe nei modi bitmap 40 (846f3fb);
  - scorrimento più veloce e copia dello schermo in RAM (4a84893, 8d487ad);
  - Fabrizio: "le prove sono OK".
- 30/11 notte: `bbs-terminal` unito in `main` (070d9f7), README riscritto (41b7c5a).
- 30/11, la **1.2**:

  | Commit | Contenuto |
  |---|---|
  | 6761513 | rubrica a 50 voci, PRINT SCREEN, controllo di APEDSK99 all'avvio |
  | 9f5263e | YMODEM, XMODEM-1K in upload, font delle 64 colonne spostato nel banco 3 |
  | f2ca0bc | scaricamento HTTP |
  | 6fc6431 | lampeggio in Viewdata |
  | fe97512 | documenti, prove, schermate |
  | bd41b2b | HTTP solo file singoli: le immagini disco non vengono salvate |

- 30/11 pomeriggio: verificato che il chip RAM di APEDSK99 ha 24K che il TI non vede (sezione 3.F). Solo idee, nessuna modifica.

### Firmware, ROM e prove
- **Firmware:** `Arduino/APEDSK99_012n`, **invariato dalla 1.1**; la 1.2 è solo ROM. Comandi di rete >70–>73. Sull'Uno restano circa 440 byte di flash. Harness 31/31.
- **ROM:** APEDSK TERMINAL **1.2**, `ROM/APETERM8.bin` (inglese). L'italiana si ottiene con `ROM/build.sh it <file>`.
- **Prove:** `ROM/test_rom.py`, **32** prove, verdi con entrambe le DSR (`APEDSK_DSR=APEDSKPR.DSR`). Co-simulazione verde.

### Hardware di Fabrizio
- Configurazione: FinalGROM 99, TMS9918 senza F18A, shield W5100, router a `.1`.
- Funzionano 1.0 e 1.1: ANSI e PETSCII in tutti gli schermi del 9918, compresa Retrocampus BBS.
- **La 1.2 non è ancora stata provata** (gli è stata mandata la ROM bd41b2b). Da provare:
  1. avvio senza APEDSK99 nel box: deve comparire il messaggio, non bloccarsi;
  2. rubrica con più di 25 voci, LOAD e SAVE;
  3. PRINT SCREEN su disco e su `PIO`;
  4. YMODEM e XMODEM-1K con una BBS vera;
  5. HTTP da un server di casa (http, non https);
  6. lampeggio in Viewdata.
- **Attenzione:** nelle foto di Fabrizio i colori strani sono un difetto del suo monitor; l'immagine è a due colori.

---

## 2. Cosa fa la 1.2 (dettagli in `docs/BBS-terminal.md`)

### Avvio
- `APECHK` in `menu.a99` cerca una scheda la cui DSR abbia il sottoprogramma `MDSK`: ce l'hanno tutte e due le DSR di APEDSK99.
- Se non la trova, compare "APEDSK99 is not in the expansion box." e non scrive niente sulla scheda (FWOK = 3).

### Rubrica
- Fino a 50 voci (MAXN 50).
- La tabella è a >3000, nella RAM bassa.

### PRINT SCREEN (F9 P)
- Scrive le righe della BBS in un file DIS/VAR 80, in ASCII, togliendo gli spazi finali.
- Il nome proposto è `DSK1.SCREEN` (scelto da me). Con `PIO` va alla stampante virtuale, quindi sulla SD e via FTP.
- `SCRLN` (banco 3) converte con le tabelle `T437`, `T40` e `TPET`, generate da `scrtab.py`.
- Per le 64 colonne si tiene un'ombra dei codici, `SH64`, a >B000.

### Trasferimenti
- **Download:** XMODEM, XMODEM-1K e YMODEM vengono riconosciuti da soli. Con YMODEM vale il nome scritto sul TI.
- **Upload:** il protocollo si chiede ogni volta (`X=XMODEM K=XMODEM-1K Y=YMODEM`).
  - XMODEM-1K manda blocchi da 1024 byte finché restano almeno 4 settori.
  - YMODEM manda prima il blocco 0 (nome e dimensione), poi i dati come XMODEM-1K, e alla fine un blocco 0 vuoto.
- La BBS finta ha i comandi `YSEND` e `YRECV`.

### HTTP (tasto G nella lista, `http.a99` nel banco 2)
- Funziona solo con `http://`: https è impossibile per TI e Arduino.
- Manda `GET path HTTP/1.0` con `Host:` e si aspetta 200; qualsiasi altra risposta (301, 404) viene mostrata.
- Il corpo arriva finché il server chiude e passa da `XSTORE`: un file TIFILES mantiene il suo tipo, tutto il resto diventa DIS/FIX 128.
- Salva **solo file singoli**, sul disco montato indicato (`DSKn.NOME`).
- Un'immagine `.dsk` viene rifiutata con "A disk image: not saved.". La prima versione la scriveva su tutto un disco montato; Fabrizio non la voleva e l'ho tolta.
- **Trappole già incontrate:**
  - prima di CONNECT bisogna scrivere >D0 in >5FF8, il Force Interrupt dell'FD1771; senza, dopo una chiamata al disco il firmware salta i comandi di rete;
  - CALLST vale **>FF** quando tutto va bene;
  - TXPUT perde R2 e TXFLSH perde R1–R5.

### Viewdata
- L'attributo Flash (>08) vale dalla posizione dopo, Steady (>09) da quella stessa.
- Ogni mezzo secondo `VBLINK` ridisegna le righe che contengono >08.
- Niente doppia altezza: scelta di Fabrizio.

### Testi
- Menu di sessione in italiano: " H=RIAGG. D=SCARICA U=CARICA P=STAMPA" (H resta il tasto per riagganciare).

### Banchi (bd41b2b)

| Banco | Contenuto | Liberi |
|---|---|---|
| 0 | lista, popup, opzioni, file, controlli all'avvio (`menu.a99`) | 426 |
| 1 | terminale, ANSI, PETSCII, comando PRINT SCREEN, lampeggio (`term.a99`, `pet.a99`) | 410 |
| 2 | XMODEM / YMODEM, HTTP, PETSCII / Viewdata (`xmodem.a99`, `http.a99`, `special.a99`) | 306 (italiano 304) |
| 3 | bitmap 40, righe di PRINT SCREEN, tabelle, font a 64 colonne (`bitmap6.a99`, `scrtab.a99`, `font64.a99`) | 2.578 |

- Il codice nuovo va nel banco 3, che si chiama con FAR3 **solo dal banco 1**; dal banco 2 non si arriva al 3.
- Le etichette sono globali fra i banchi: le collisioni sono frequenti (PS1, XY1, HP1…), conviene usare prefissi nuovi.
- `JNE` lunghi non arrivano a destinazione: si risolve con un `B @` o spostando il codice in sottoprogrammi.

### RAM (32K)

| Indirizzo | Contenuto |
|---|---|
| >2000 | variabili V, fino a V+>AD9 |
| >3000–>3C7F | rubrica (la pila parte da >3FF0 e scende) |
| >A000 | font della bitmap a 40 o 64 colonne |
| >A800 | XBUF |
| >AC00 | SECBUF |
| >AD00 | TIHDR |
| >B000 | SH64 |
| >B600 | URL dell'HTTP |
| >B650 | host:porta |
| >B800 | copia del font dei menu |
| >C000 | pagina Viewdata, oppure ombra della bitmap |
| >D000 | copia dei pixel |
| >E700–>FD25 | copia dei colori in COL |
| scratchpad >8380–>83A7 | ciclo SPF dello scorrimento in bitmap |

### Comandi
```
cd apedsk99_mod
export XDT99=<cartella di xas99.py> TI99HEADLESS=<clone di ti99-headless>
ROM/build.sh                                   # APETERM8.bin e lo spazio dei banchi
ROM/build.sh it <file>                         # ROM italiana
python3 -W ignore ROM/test_rom.py              # 32 prove, circa 6 minuti
APEDSK_DSR=APEDSKPR.DSR python3 -W ignore ROM/test_rom.py
python3 -W ignore harness/cosim/test_cosim.py
harness/run.sh                                 # firmware, 31 controlli
python3 ROM/screenshots.py                     # docs/screenshots/
python3 harness/fake_bbs.py 2325 0.0.0.0 raw   # BBS finta in LAN, per provare dal TI vero
```
- Le porte sono fisse: 2324 (telnet), 2325 (raw), 2380 (HTTP in `test_http`). Non lanciare due suite insieme e non compilare mentre una suite gira: la suite usa `APETERM8.bin`.
- Le schermate 12 e 13 cambiano a ogni giro solo per l'orologio: non vanno committate per questo.
- Per misurare un tempo: `m.until` sulla routine (indirizzi in `ROM/apeterm.lst`), poi contare i frame fino al ritorno in FAR3 (>6058, >606C, >6080).

---

## 3. Sviluppi possibili da qui

### A. Dopo le prove di Fabrizio sulla 1.2
Correggere quello che emerge. Nient'altro è in sospeso.

### B. Modifiche al firmware (Fabrizio ha chiesto "solo per sapere": **non iniziare senza il suo via**)
Lui le vorrebbe tutte insieme, per aggiornare l'Arduino una volta sola. Sull'Uno restano circa **440 byte** di flash.

| Modifica | Stima flash | Note |
|---|---|---|
| HTTP: un'immagine `.dsk` (o qualsiasi file) salvata intera come file nella cartella corrente della SD | 150–250 | tre comandi nuovi: crea, scrivi, chiudi un file in `DSKfolder` (la cartella di `CDIR`). SdFat open/write/close sono già usati dalla stampante. Lato ROM: in `http.a99`, invece di rifiutare l'immagine, si chiede un nome tipo `GIOCO.DSK`; poi si monta con `CALL MDSK` |
| FTP da un server qualsiasi (per esempio ftp.whtech.com, anonimo), scrivendo sulla SD | 200–400 | la libreria FTP c'è già (FGET), ma oggi usa solo il server configurato. Il W5100 ha 4 socket: durante l'FTP la sessione telnet va chiusa |
| Creare e cancellare cartelle sulla SD | 300–600 | mkdir e rmdir di SdFat oggi non sono collegati; rmdir deve controllare che la cartella sia vuota. Da decidere se come CALL della DSR o come comando del terminale |
| Gateway e DNS impostati dal terminale (router non a `.1`) | qualche decina | `Ethernet.setGatewayIP` e `setDnsServerIP`; l'indirizzo andrebbe nelle opzioni o nel file della rubrica |
| Copia di blocchi fra la RAM nascosta da 24K e la RAM del TI (vedi 3.F) | 80–120 (stima a occhio) | un solo comando generico; tutto il resto lato ROM |

- **Somma:** 650–1.250 byte senza la copia dei blocchi, quindi **tutto insieme quasi certamente non ci sta**. L'immagine su SD ci sta di sicuro, più forse una delle altre.
- **Per fare spazio:**
  - accorciare i messaggi in flash;
  - togliere comandi poco usati (da concordare);
  - oppure Arduino Mega (cambio hardware).
- **Misura vera, prima di promettere:** `harness/size.sh` richiede `arduino-cli`, ArduinoCore-avr e le librerie (Ethernet 2.0.x, SdFat 1.1.4, FTP e NTP di Industrial Shields).
  - Qui il proxy blocca downloads.arduino.cc, apt e i mirror Ubuntu; GitHub invece funziona.
  - In una sessione precedente ho scaricato in `/home/claude/avr`, ma **non ancora estratti né configurati** (la cartella non sopravvive tra le sessioni: va riscaricata):
    - avr-gcc 14.1 (github.com/ZakKemble/avr-gcc-build, `avr-gcc-14.1.0-x64-linux.tar.bz2`);
    - arduino-cli 1.1.1 (github.com/arduino/arduino-cli).
  - Restano da prendere da GitHub: arduino/ArduinoCore-avr, arduino-libraries/Ethernet, greiman/SdFat (tag 1.1.4) e le librerie FTP/NTP di Industrial Shields.
  - Configurazione: un `platform.local.txt` con `compiler.path` che punta ad avr-gcc.
  - Come dice `size.sh`, i valori assoluti sono circa 2 KB sopra quelli dell'IDE: conta la **differenza** tra prima e dopo la modifica.

### C. Altre idee già discusse, a costo zero sul firmware
- Formato **V9T9** (file "nudi" con intestazione di 128 byte diversa da TIFILES) riconosciuto in HTTP e XMODEM, così anche quei programmi mantengono il loro tipo.
- Protocollo di upload salvato per ogni BBS: servirebbe un campo nel popup, ma il banco 0 ha poco spazio.
- Tasto "reveal" per il testo nascosto (conceal) in Viewdata.
- Velocità di disegno dei caratteri in bitmap 40 (B6PUT): non è mai stata misurata dopo la copia in RAM.

### D. Scartato o rimandato da Fabrizio
- Rubrica a 99 voci (bastano 50).
- Doppia altezza in Viewdata.
- Scrittura di un'immagine disco sopra un disco montato.
- Cattura continua della sessione (meglio PRINT SCREEN).
- Punter.

### E. Limiti noti
- Quasi tutto il web reindirizza a https: il terminale mostra il 301.
- Durante un download continuo, FCTN-9 viene letto solo nelle pause del server (vale per HTTP e per XMODEM).
- Bitmap 40: le minuscole con discendente non scendono sotto la riga.
- Viewdata:
  - conceal nasconde per sempre;
  - il cursore resta nascosto finché la BBS non manda DC1.

### F. RAM nascosta da 24K (verificata il 30/11; Fabrizio: "per ora non facciamo niente")
**Cosa si è verificato** (dal codice e dall'hardware originale `jambuur/APEDSK99`, non ancora provato sul box vero):
- Il chip è un **IS61C512** (64K×8), dallo schema KiCad. Gli indirizzi del TI arrivano al chip uno a uno.
- La GAL (`wincupl/APEDSK99.PLD`) attiva il chip solo per >2000–>3FFF, >4000–>5FFF (DSR) e >A000–>FFFF: sono 40K, cioè i 32K del TI più 8K di DSR.
- Restano **24K liberi: >0000–>1FFF, >6000–>7FFF, >8000–>9FFF**. Il TI non li vede (a quegli indirizzi rispondono console e cartuccia). L'Arduino sì: `set_addressbus()` manda tutti i 16 bit e, con la GAL spenta (TI_BUF), comanda CE e WE direttamente. Quindi `read_DSRAM` / `write_DSRAM` funzionano anche lì.
- Lo dice anche il README di Jochen Buur: ci sono 24K in più per altra DSR, codice o dati condivisi.
- Oggi il firmware usa solo >4000–>5FFF.
- Prova rapida sull'hardware, se servirà: un firmware di test che scrive e rilegge un byte a >6000.

**Possibilità discusse:**
- **Il passo base:** un comando generico del firmware che copia N byte fra la zona nascosta e un indirizzo che il TI vede (stima 80–120 byte di flash, da misurare). Gli usi poi stanno in ROM. Velocità: decine di µs a byte, circa decine di ms per 1K, con il TI fermo durante la copia.
- **Storia dello scorrimento nel terminale:** la più utile. La RAM a 32K del terminale è quasi piena; 24K sono circa 600 righe da 40 colonne da rileggere con un tasto.
- **Appunti e memoria persistente:** i dati restano finché l'Arduino è acceso, anche cambiando programma o cartuccia (per esempio un testo dal terminale a un editor senza disco).
- **Pezzi di DSR in più:** routine tenute nei 24K e copiate in >4000–>5FFF quando servono (oggi si potrebbe già fare dalla SD, più lentamente).
- **Disco in RAM:** circa 96 settori, poco utile rispetto alla SD. Scartato.
- **Indipendente dai 24K:** l'Arduino può già leggere e scrivere tutta l'espansione da 32K del TI. Si potrebbe caricare un programma EA5 dalla SD o da HTTP direttamente in memoria, oppure salvare la RAM sulla SD per il debug (non è uno stato completo: VDP e scratchpad restano fuori). Anche questo costa flash.
- **Proposta, se un giorno si fa:** copia generica + storia dello scorrimento, nel pacchetto unico di modifiche al firmware (3.B), in concorrenza con l'immagine `.dsk` sulla SD per gli stessi 440 byte.
