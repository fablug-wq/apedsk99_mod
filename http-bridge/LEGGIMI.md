# TI WEB BRIDGE

Leggere le pagine web sul TI-99/4A con APEDSK TERMINAL. (English: [README.md](README.md))

L'opzione HTTP del terminale (tasto G nella lista) scarica soltanto file su disco, e solo in `http://`. Per *leggere* le pagine, compresi i siti in https che ormai sono quasi tutto il web, si usa un piccolo programma Python su un PC della rete di casa. Il TI si collega in telnet come a una BBS; il programma scarica la pagina, la trasforma in testo semplice impaginato per lo schermo del TI e la manda una schermata alla volta. Sul TI non cambia niente: né firmware né ROM.

```
TI-99/4A + APEDSK TERMINAL  --telnet-->  PC: ti_web_bridge.py  --HTTP(S)-->  qualsiasi sito
```

## Cosa fa

- Al collegamento chiede le colonne (40, 64 o 80).
- Apre qualsiasi indirizzo: se manca `https://` lo aggiunge; `?parole` cerca con DuckDuckGo.
- Due modi, si passa dall'uno all'altro con `M`:
  - **READ** (lettura, il predefinito): solo l'articolo. Toglie menu, footer, colonne laterali, banner dei cookie e tutto quello che sta in `<nav>`, `<header>`, `<footer>`, `<aside>`. Se è installato `trafilatura` l'estrazione la fa lui; altrimenti c'è un estrattore interno che tiene `<article>` / `<main>` e scarta il contorno guardando tag, classi e id.
  - **FULL** (completa): tutto il testo visibile della pagina, menu compresi.
- Script, stili ed elementi nascosti non arrivano mai al TI, in nessuno dei due modi.
- I link sono numerati nel testo (`[4]`); `L` li elenca, scrivendo il numero si apre.
- Titoli in maiuscolo, paragrafi mandati a capo fra le parole, una colonna prima del bordo dello schermo.
- Le lettere accentate e i caratteri tipografici diventano ASCII (`è` → `e`, virgolette curve → `"`, trattini → `-`).
- Ogni schermata viene pulita con ANSI (`ESC[2J`) e riempita senza far scorrere lo schermo; con `--plain` non manda codici ANSI.

## Cosa serve

- Python 3.8 o successivo, solo la libreria standard.
- Facoltativo ma consigliato: `pip install trafilatura` per una lettura migliore.
- Il PC deve essere collegato a Internet.

## Come si avvia

```
python3 ti_web_bridge.py                 # porta 2326, 40 colonne, 23 righe
python3 ti_web_bridge.py --rows 26       # modo bitmap 40 x 27 con la riga di stato
python3 ti_web_bridge.py --port 2400 --plain
```

| Opzione | Predefinito | Significato |
|---|---|---|
| `--port` | 2326 | porta TCP (il ponte IA usa la 2323, così possono girare insieme) |
| `--host` | 0.0.0.0 | indirizzo su cui ascoltare |
| `--cols` | 40 | larghezza predefinita, chiesta comunque al collegamento |
| `--rows` | 23 | righe di testo sul TI: 24 meno la riga di stato; 26 per il 40 × 27 |
| `--plain` | spento | niente pulizia ANSI dello schermo fra una pagina e l'altra |

Su Windows, quando compare la richiesta del firewall, consenti a Python l'accesso sulle **reti private**, altrimenti il TI non raggiunge la porta. L'indirizzo del PC è quello che `ipconfig` mostra come "Indirizzo IPv4".

L'avviso "SOCKS support in urllib3..." che può comparire all'avvio arriva da una libreria usata da `trafilatura` ed è innocuo; il programma lo nasconde.

## Sul TI

Aggiungi una voce alla rubrica: host = indirizzo del PC, porta = 2326, tipo telnet, ANSI. Poi collegati come a una BBS.

| Al prompt | Cosa fa |
|---|---|
| ENTER | pagina avanti |
| `P` / `T` | pagina indietro / inizio della pagina |
| `L` | lista dei link |
| un numero | apre quel link |
| un indirizzo | lo apre |
| `?parole` | cerca |
| `U` | chiede un indirizzo |
| `B` | torna alla pagina precedente |
| `M` | READ / FULL |
| `Q` | esce |

## Limiti

- I siti costruiti tutti in JavaScript (le web app) mostrano poco o niente: il ponte legge l'HTML che manda il server, non esegue gli script.
- La lettura interna è un'euristica: su alcuni siti lascia qualche riga di menu, su altri può perdere un paragrafo corto. `M` mostra la pagina intera; con `trafilatura` va meglio.
- Solo testo: niente immagini, niente moduli.
- Le pagine oltre 3 MB vengono tagliate.
- Provato da capo a fondo con APEDSK TERMINAL 1.2 nell'emulatore (co-simulazione) su un sito di prova locale; non ancora su siti veri.
