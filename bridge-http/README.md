# TI WEB BRIDGE

Read web pages on the TI-99/4A through APEDSK TERMINAL. (Italiano: [LEGGIMI.md](LEGGIMI.md))

The terminal's own HTTP option (key G in the list) only downloads files to disk, and only over plain `http://`. To *read* pages, including the https sites that are now almost the whole web, a small Python script on a PC on the home network acts as a bridge: the TI connects to it over telnet like to any BBS, the script fetches the page, turns it into plain text wrapped for the TI screen and sends it one screen at a time. Nothing changes on the TI side: no new firmware, no new ROM.

```
TI-99/4A + APEDSK TERMINAL  --telnet-->  PC: ti_web_bridge.py  --HTTP(S)-->  any web site
```

## What it does

- Asks on connection for the columns (40, 64 or 80).
- Opens any address: `https://` is added when missing; `?words` searches with DuckDuckGo.
- Two modes, switched with `M`:
  - **READ** (default): only the article. Menus, footers, sidebars, cookie banners and anything inside `<nav>`, `<header>`, `<footer>`, `<aside>` are dropped. With `trafilatura` installed it does the extraction; otherwise a built-in one keeps `<article>` / `<main>` and drops page chrome by tag, class and id names.
  - **FULL**: all the visible text of the page, menus included.
- Scripts, styles and hidden elements never reach the TI, in either mode.
- Links are numbered in the text (`[4]`); `L` lists them, typing the number opens one.
- Headings in upper case, paragraphs wrapped on word boundaries one column short of the screen width.
- Accented letters and typographic characters become ASCII (`è` → `e`, curly quotes → `"`, dashes → `-`).
- Each screen is cleared with ANSI (`ESC[2J`) and filled to fit without scrolling; `--plain` sends no ANSI codes.

## Requirements

- Python 3.8 or later, standard library only.
- Optional, recommended: `pip install trafilatura` for a better READ mode.
- Internet access on the PC.

## Running it

```
python3 ti_web_bridge.py                 # port 2326, 40 columns, 23 rows
python3 ti_web_bridge.py --rows 26       # 40 x 27 bitmap mode with the status line
python3 ti_web_bridge.py --port 2400 --plain
```

| Option | Default | Meaning |
|---|---|---|
| `--port` | 2326 | TCP port (the AI bridge uses 2323, so both can run) |
| `--host` | 0.0.0.0 | address to listen on |
| `--cols` | 40 | default width, also asked at login |
| `--rows` | 23 | text rows on the TI: 24 minus the status line; 26 for 40 × 27 |
| `--plain` | off | no ANSI clear screen between pages |

On Windows, allow Python through the firewall on **private networks** when asked, or the TI cannot reach the port. The PC's address is the "IPv4 Address" shown by `ipconfig`.

## On the TI

Add a phone book entry: host = the PC's address, port = 2326, type telnet, ANSI. Then connect as to a BBS.

| At the prompt | Action |
|---|---|
| ENTER | next page |
| `P` / `T` | previous page / top of the page |
| `L` | list of links |
| a number | open that link |
| an address | open it |
| `?words` | search |
| `U` | ask for an address |
| `B` | back to the previous page |
| `M` | READ / FULL |
| `Q` | quit |

## Limits

- Sites built entirely in JavaScript (web apps) show little or nothing: the bridge reads the HTML the server sends, it does not run scripts.
- The built-in READ mode is a heuristic: on some sites it keeps a stray line of menu, on others it may drop a short paragraph. `M` shows the whole page; `trafilatura` does better.
- Only text: no images, no forms.
- Pages larger than 3 MB are cut.
- Tested end to end with APEDSK TERMINAL 1.2 in the emulator (co-simulation) against a local test site; not yet against real sites.
