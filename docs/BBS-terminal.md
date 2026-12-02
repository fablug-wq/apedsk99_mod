# Network terminal for telnet BBSes – design notes

Status, 2 December 2026 (the user manual of the whole cartridge: [MANUAL.md](MANUAL.md)):

- **firmware:** done, tested in the PC harness and in the co-simulation (below);
- **APEDSK TERMINAL 1.2**, the terminal cartridge (`ROM/`): written in assembly; a list of up to 50 BBSes, each with its own settings in a popup; ANSI in 40 × 24 (text), 40 × 27 two-colour, 40 × 25 in colour or 64 × 24 (bitmap) on the TMS9918, 80 × 25 with colours on the F18A; PETSCII (Commodore 64) in 40 × 24, 40 × 27 two-colour or 40 × 25 in colour, Viewdata (Prestel) in 40 × 24, both with full colours on the F18A; telnet or raw TCP; XMODEM, XMODEM-1K and YMODEM; PRINT SCREEN; HTTP download (files and disk images); tested on the emulated console against the real firmware and DSR;
- **the cartridge** (since 2 December): 128K ROM + GROM with APEDSK COMMANDER and 4A DOS APEDSK beside the terminal;
- **real hardware:** 1.0 and 1.1 tested by Fabrizio on his machine (TMS9918, W5100 shield, FinalGROM 99): ANSI and PETSCII in all the TMS9918 screens, Retrocampus BBS; 1.2 not tested yet.

Screenshots from the emulator: `docs/screenshots/`. The early mockups: `docs/terminal-mockup.html` (open it in a browser).

## Why a dedicated program

Existing TI terminal programs (Telco, Fast-Term…) drive the TMS9902 of the RS232 card directly through CRU >1300. APEDSK99 does not decode the CRU and cannot emulate a 9902, so they can't use it. The only way to run them on a network is a real RS232 card plus a WiFi modem (ESP8266 with AT commands).

So the firmware offers a raw TCP pipe, and a program written for it does the rest. No DSR change: the program writes `CALLBF` and `ACOMND` directly, so it works with the standard DSR and with APEDSKPR.

## Firmware commands

| Code | Command | TI → `CALLBF` (>5FC8) | Result |
|---|---|---|---|
| >70 | CONNECT | `host[:port]` + >00, max 31 characters; host name or dotted IP; default port 23 | `CALLST` (>5FC6) >FF ok, 2 = can't connect |
| >71 | SEND | [0] = n (1–31), [1..n] data | `CALLST` >FF ok, 2 = not connected |
| >72 | RECV | — | [0] = n (0 = nothing yet, >FF = connection closed), [1..n] data |
| >73 | CLOSE | — | `CALLST` >FF |

Writing the code to `ACOMND` (>5FE8) runs the command: the Arduino halts the TI, executes, releases it, so the result is there at the next instruction. Bytes are raw, with no TI BASIC screen bias.

Facts that matter for the program:

- **Never trust `CALLBF[0]` blindly** after RECV: a value above 31 other than >FF means the firmware does not have the terminal commands.
- **Firmware detection** at start: write >FE to `CALLBF[0]`, send RECV. If >FE is still there, older firmware ignored the command.
- **A drop by the other side** shows up as RECV = >FF once all data has been read. Right after the drop SEND may still report success (the W5100 accepts data in CLOSE_WAIT).
- Every byte the TI writes into `CALLBF` also halts the TI for a moment (the Arduino sees the write and ignores it), so SEND costs a little more than RECV.
- The connection stays open between commands, also while printing, `FGET`, `FPUT` and `TIME` run. During an FTP transfer all 4 W5100 sockets are in use (telnet, NTP, FTP control, FTP data).
- If the network dies during a SEND, the Ethernet library can keep the TI halted until the TCP timeout.

### Implementation notes (firmware)

- `case 112…115` in `APEDSK99_012n-G-AD99cmd.ino`, using the global `client`, which was unused before. `EtherStop()` no longer calls `client.stop()`.
- `EtherStart()` is unchanged: with Ethernet 2.0.x, `W5100.init()` resets the chip only on the first call; later `Ethernet.begin()` calls only rewrite MAC/IP/gateway/subnet, and open sockets survive.
- The shared pin (`ETH_CS` = `TI_INT`, PD2, active low) already selected the W5100 on every TI write before this change, without SPI clock, so with no effect. Nothing changes electrically.
- Status codes are written to `CALLST` directly: `CALLstatus()` with an error code would overwrite `CALLBF` with the error text.
- Cost: about +390 bytes of flash (about 440 left), no static RAM; 32 bytes of stack during the command.

## The terminal program: APEDSK TERMINAL 1.2

A 128K bank-switched cartridge ROM (`ROM/APETERMC.bin`): 8K banks, non-inverted (a write to >6000 + 2 × n selects bank n), file name ending in C, as the FinalGROM 99 wants for a mixed ROM + GROM image (with 8 it would take the ROM and the GROM as two images); banks 0-3 the terminal, 4-7 the commander, 8 4A DOS APEDSK's ROM, 9-15 empty. With it a GROM (`ROM/APETERMG.bin`): 4A DOS APEDSK's, with the menu of `ROM/grom.gpl`. The menu is in the GROM, not in the ROM's header, so a reset with any bank selected (4A DOS's Q leaves bank 8) still shows it; each entry selects its bank, then starts: 2 FOR APEDSK TERMINAL, 3 FOR APEDSK 4ADOS, 4 FOR APEDSK COMMANDER (below). Until 1.2 the ROM was 32K, four banks, then 64K with the commander.

- `ROM/APETERMC.bin`: English.
- The Italian texts are still in the source but no longer built or tested.
- Older versions: `ROM/v0.2/` (8K, 40 columns, `DSK1.BBSLIST`), for loaders without banks.

Sources:

- `ROM/apeterm.a99`: equates, variables, and the code the banks share (header, start, calls between banks, network calls, keyboard, VDP, DSRLNK, the PAB, the disk DSR's subprograms, the bytes to send);
- `ROM/menu.a99`, bank 0: the BBS list, the connection popup, the options, LOAD / SAVE, the firmware check and the F18A check;
- `ROM/term.a99` and `ROM/pet.a99`, bank 1: telnet, ANSI, PETSCII, the screen;
- bank 2: `ROM/xmodem.a99`, `ROM/http.a99` and `ROM/special.a99`: XMODEM / YMODEM, the HTTP download; the PETSCII and Viewdata fonts and palettes, the Viewdata page;
- bank 3: `ROM/bitmap6.a99`: 40 × 27 and 40 × 25 COL in bitmap mode (cells of 6 × 7), PRINT SCREEN's rows as ASCII (`scrtab.a99`, from `scrtab.py`); the 64-column font, copied to the 32K (>A000) when a 64-column session starts. XMODEM, PETSCII and Viewdata were in bank 3 in the first 1.1; they moved to bank 2 while a fault on Fabrizio's console was being chased, which turned out to be the F18A check below.
- banks 4–7: APEDSK COMMANDER (`ROM/cmdr.a99`, `cmdv.a99`, `cmimg.a99`, `cmfile.a99`; texts from `cmtext.py`): [COMMANDER.md](COMMANDER.md);
- texts in `ROM/text_*.a99` (menus) and `ROM/term_*.a99`, `ROM/xm_*.a99` (session, transfers: bank 1, which shows them);
- generated: `font.a99` (`font.py`, 40/80 columns), `font64.a99` (`font64.py`), `inv0.a99` and `inv1.a99` (`inverse.py`), `special_font.a99` (`special.py`: the PETSCII graphics and a few Viewdata signs).

Banks 1 and 2 call each other with `FAR1` / `FAR2`, bank 1 calls bank 3 with `FAR3` (a routine address after the call): XMODEM uses the status row of bank 1, the terminal the fonts and the Viewdata page of bank 2. A routine of bank 1 called from bank 2 can only read texts of bank 1 or of RAM, so the transfer texts stay in bank 1.

Both entries start in bank 0 (`START` and `STARTC` set `CMODE`, then `START0`: the F18A check, the screen, the APEDSK99 check); the commander needs APEDSK99 but not the network commands, so it starts with older firmware too. The shared code is repeated in every bank, so each byte added there costs eight.

It needs the 32K memory expansion and the firmware of this mod (`APEDSK99_012n`), and works with either APEDSK99 DSR: XMODEM uses the subprograms >14 and >15, which both have (APEDSKPR drops only >16). All the tests pass with both: `APEDSK_DSR=APEDSKPR.DSR` makes the co-simulation start with the printer DSR. In the cartridge menu it is APEDSK TERMINAL. The screens below are named as in the English ROM.

### Using it

1. Choose APEDSK TERMINAL from the cartridge menu.
2. It looks for APEDSK99 in the expansion box first: a card whose DSR has the subprogram MDSK (both APEDSK99 DSRs). Without one it says so and writes nothing to the card (with no card there, the reads of its RAM would give anything). Then it checks the firmware (CLOSE, then RECV with the sentinel). Older firmware, or no answer: a screen that says so, and any key goes back to the title screen. It also checks for an F18A: unlocked, status register 1 must read >E0 twice in a row. One read is not enough: a TMS9918 with interrupts off keeps its frame flag set, and with the sprite flags left by the screen before it can read >E0 once (it did on Fabrizio's console, and PETSCII then set the F18A registers on the 9918: 32 columns, the name table over the patterns). The read clears the 9918's flag; the F18A answers >E0 every time.
3. The **BBS list** (the main screen) starts empty: nothing is read from disk until L.
   - Up to 50 BBSes (the list is at >3000 in the low memory), 15 on the screen; FCTN-E / FCTN-X choose one, and the list scrolls. Under the list: the chosen one and how many there are (`3/12`).
   - ENTER opens the **connection popup** with the chosen BBS; **N** opens it empty, for a new one.
   - **L** LOAD and **S** SAVE the whole list, from or to the file named on the row that appears, `DSK1.APENET` at first, then the last name used. ENTER does it, FCTN-9 gives up. What the popup saves stays in memory until S (or power-off).
   - **O** the options of taste.
   - **G** the HTTP download (below).
   - **FCTN+= QUIT**: the only way out. It puts the F18A back as at power-up (unlocked, the 9918 palette, its registers reset), so the title screen and whatever runs next find it clean.
4. During a session: what you type goes to the BBS. FCTN-9 opens the menu on the status row:
   - H hangs up and goes back to the list (in both languages);
   - D downloads, U uploads a file (XMODEM, below);
   - P (PRINT SCREEN) writes the BBS rows to a file (below);
   - any other key carries on.

   FCTN-= does nothing in a session. When the BBS hangs up, the status row says so and any key goes back.

### The connection popup

```
 ┌───────────── CONNECTION ─────────────┐
 │>Name ..... Retrocampus               │
 │ Host ..... bbs.retrocampus.com       │
 │ Port ..... 6510                      │
 │ Type ..... < PETSCII >               │
 │ Screen ... < 40x24 >                 │
 │ Echo ..... < AUTO >                  │
 │ Enter .... < CR >                    │
 │ Protocol . < RAW >                   │
 │ Charset .. < UK >                    │
 │                                      │
 │                                      │
 │  CONNECT    SAVE    ERASE   BACK     │
 └──────────────────────────────────────┘
```

- FCTN-E / FCTN-X go from field to field; below Charset, the row of the buttons.
- Name (15 characters), Host (25: no spaces, no `:`), Port (5 digits; empty: 23): letters write, FCTN-S deletes.
- The fields `< … >`: FCTN-S and FCTN-D (or the space bar) change the value.
  - Type: ANSI, PETSCII, VIEWDATA. Choosing it also sets the protocol: RAW for PETSCII (in telnet the byte >FF, the C64's pi, would be IAC), TELNET for the others; it can be changed after.
  - Screen: 40x24 (text mode, the fastest), 40x27 BW, 40x25 COL and 64x24 (bitmap mode, without the F18A), 80x25 (only with an F18A). ANSI can use all of them; PETSCII 40x24, 40x27 BW or 40x25 COL; Viewdata 40x24. With an F18A PETSCII and Viewdata always use its 40 columns in colour (25 and 24 rows), whatever the field says.
  - Echo: AUTO (local echo while the server has not said WILL ECHO: off with BBSes, on with plain services and raw TCP), YES, NO.
  - Enter (ANSI): CR, or CR LF (what POP3, SMTP and most line-based services want).
  - Protocol: TELNET, or RAW (plain TCP: no negotiation, every byte is data).
  - Charset (Viewdata): UK, or IT, the Italian characters of Televideo.
- The buttons: FCTN-S / FCTN-D choose (in inverse), ENTER presses; there the initials C, S, E, B press them too.
  - CONNECT calls with these settings, saved or not;
  - SAVE puts the BBS in the list (a new one at the end, or the one opened, changed); with no name, the host's;
  - ERASE takes it out of the list (only for one opened from the list);
  - BACK, or FCTN-9 anywhere, closes it and keeps nothing.
- ENTER in a field jumps to CONNECT: N, the host, ENTER, ENTER calls a BBS without saving it.
- If the call fails, the popup stays, with `Connection failed.`

Keys in an ANSI session:

| Key | Sends |
|---|---|
| ENTER | CR (>0D), or CR LF (>0D >0A) with Enter = CR LF |
| FCTN-S | BS (>08) |
| FCTN-1 (DEL) | DEL (>7F) |
| FCTN-7 (AID) | ESC (>1B) |
| FCTN-E / X / D | ESC [ A / B / C (up, down, right) |
| CTRL-A … CTRL-Z | >01 … >1A |

PETSCII and Viewdata have keys of their own: in their sections below.

### The list: LOAD and SAVE

ROM is read-only and RAM is lost at power-off, so the list is kept **in a file on disk**, read and written through the normal DSR file calls (the ROM has its own DSRLNK). This costs no Arduino flash and works with both DSRs. Nothing is read or written unless asked, and the file name is always shown before touching the disk.

The file is DIS/VAR 80, one record per BBS, at most 50:

```
Retrocampus|bbs.retrocampus.com:6510|TP C40 E0 N0 P1 S0
Local test|192.168.1.10:2323|TA C80 E0 N0 P0 S0
```

The third field holds the settings, a letter and a value each, separated by spaces:

| Letter | Setting | Values |
|---|---|---|
| T | type | A ANSI, P PETSCII, V Viewdata |
| C | screen | 40 (40x24), 64, 80, 40x27 (BW), 40x25 (COL) |
| E | echo | 0 AUTO, 1 YES, 2 NO |
| N | Enter | 0 CR, 1 CR LF |
| P | protocol | 0 telnet, 1 raw |
| S | Viewdata characters | 0 UK, 1 Italian |

What is missing, or not understood, keeps its default (ANSI, 40, AUTO, CR, telnet, UK), so the files of 1.0 (`#…` options, then `name|host[:port]`) still load: the options line is skipped. A host without `:port` keeps the port empty (23). The file can be made on a PC too (a text file put on the disk image with xdm99). If it cannot be read or written (no disk, no file, protected, full), the screen says `Disk error.` and nothing in memory changes. Columns 80 saved and loaded on a console without F18A give 40 at the call.

### Options of taste

O in the list; 1–3 change them; FCTN-9 goes back. They are not saved: at every start they are the defaults.

- palette: white on blue, green on black, black on cyan (menus, 40 and 64 columns, two-colour sessions);
- status row: on (the BBS gets 23 rows) or off (24 rows); in 80 columns the BBS has 25 rows either way, and so PETSCII with the F18A, Viewdata 24;
- ANSI colours: yes (default) or no, for 80 columns: the 16 ANSI colours, or the two of the palette.

The options screen says whether an F18A was found.

### Telnet

As implemented in `TNBYTE` (the `Telnet` struct in `harness/test_terminal.cpp` is the same logic in C++):

- Server WILL ECHO and WILL SGA → answer DO (otherwise no echo and no character mode). WILL ECHO / WONT ECHO also switch the AUTO local echo off / on.
- Server DO TTYPE → WILL TTYPE; on SB TTYPE SEND answer SB TTYPE IS `ANSI`, `PETSCII` or `VIEWDATA`, the type of the session.
- Server DO NAWS → WILL NAWS + SB NAWS with the screen size.
- Anything else: WONT / DONT. DONT / WONT from the server: no answer.
- IAC IAC = one >FF data byte.
- With Protocol RAW none of this: every byte is data, also in a transfer.
- During a file transfer: IAC WILL BINARY and IAC DO BINARY at the start, WONT / DONT at the end; >FF is doubled out and undone in, the other commands are skipped.

### Screen

- **40 columns**: TMS9918 text mode. Characters 32–95 come from the console GROM (>06B4), 96–255 from the ROM: true lower case, CP437 accented letters, box drawing (single, double, mixed), blocks, shades, some symbols. The GROM's 7 rows go into rows 0–6 of the pattern (not 1–7, as the console does), so capitals, digits and lower case share one baseline (row 6) and the descenders of g, p, q, y use row 7; the accented capitals are drawn on the same baseline with the accent on row 0.
- **40 × 27** (ANSI, PETSCII; `ROM/bitmap6.a99`, bank 3): the bitmap of the 64 columns, with cells of 6 × 7 pixels: 40 columns from pixel 8 (bytes 1–30 of each line), 27 rows from line 0 (189 of the 192 lines). ANSI gets 26 rows (NAWS 40×26) and the status row, PETSCII the 25 rows of the C64 and the status row. The font is the menus' (ANSI) or the PETSCII one, kept in the 32K at >A000 and fitted to the 7 rows by `FNT7`: letters, digits and signs take 6 rows (0–5) and row 6 stays blank, so one pixel line always parts two rows of text and an inverse cell keeps its letter whole. Of the 8 rows a descender (g, p, q, y) drops the blank top row, the others the blank bottom one; of the 7 left a blank top row goes (lower case, signs, which keep their 5 rows), or else a middle one (capitals, digits): the one whose pixels the rows next to it have too (rows 3, 2, 4, 1, 5 in turn), or the one with the fewest of its own. Graphics (CP437 176–223, PETSCII screen codes 64–127 but the capitals of the lower-case set, any glyph that uses both the top and the bottom row) keep rows 0–5 and row 6 takes row 7 too, so lines and blocks stay joined. PETSCII's 128–255 are the inverse of 0–127. A cell spans one or two bytes of a line, read from the mirror, masked and written to both. A shadow of the codes (>C000) serves PETSCII's DEL and INST. A mirror of the screen in the 32K (>D000: 7 lines of 30 bytes for each row, the status row included; in COL the colours too, at >E700) is written together with the VDP by every character, cursor and clear; it is circular: `B6TOP` is the mirror row shown at the top. Scrolling moves `B6TOP` on, clears the row that comes in at the bottom and writes the whole screen from the mirror to the VDP, block by block (8 lines, 256 bytes in a row in the VDP), with no VDP reads: the addresses of a block's 8 lines are written into a loop run from the scratchpad (>8380–>83A7, the GPL stacks; no wait states), which writes its 30 byte columns. In COL nothing goes past line 183 (the disk buffers from >37D8). Clearing writes the 240 bytes of a whole block in one run. Two colours.
- **40 × 25 COL** (ANSI, PETSCII): the same cells with colours. The TMS9918 bitmap has a colour byte (foreground, background) for each line of 8 pixels, so every character writes the colour bytes of the lines it touches; a 6-pixel cell shares its bytes with its neighbours, and where two colours meet in a byte the last one written wins (a few pixels of colour clash, as on the ZX Spectrum). PETSCII: the 16 colours of the C64 on black, mapped to the 15 of the TMS9918 (`C64TI`); ANSI: the 16 SGR colours, foreground and background (`ANSITI`; with the ANSI colours option off, the palette). 25 rows for the BBS and the status row (26 × 7 = 182 lines). The full colour table takes 6K: here colours are at >0000 and patterns at >2000 (R3 >7F, R4 >07), so that the only lines reaching the disk buffers at >37D8 (lines 184–191, right side) are pixels that are never written, and their colour bytes make them black. Scrolling moves the colours too (23 blocks, lines 0–183). For the same reason the PAB and the transfer buffers are at >1B80–>1E7F, free in every mode (they were at >3200).
- **64 columns**: TMS9918 bitmap mode (graphics II), 4×8-pixel cells, two per 8×8 pattern, on the plain VDP. Font: [Tasword 3](https://damieng.com/typography/zx-origins/tasword/) by Damien Guard, licensed CC BY-SA 3.0, from its ZX Spectrum 64-column original; accented letters, `` ` ``, `^` and box drawing added in `ROM/font64.py`. The colour table is 2K shared by the three thirds of the screen (R3 = >9F), so the disk buffers at the top of VDP RAM stay untouched. Two colours. Writing a character is a read-modify-write of 8 bytes, so this mode is slower (see Speed).
- **80 columns (F18A)**: the F18A's 80-column text mode, unlocked, with 30 rows (R49 >40): 25 for the BBS (NAWS 80×25, as the PC screens ANSI art is drawn for), the status row, 4 blank. A colour byte for each position (R50 >02, foreground in the high nibble): names at >0000, patterns at >2000 (the 40-column font, copied), colours at >2800. With ANSI colours the F18A palette gets the 16 colours of the PC (the 9918 palette is put back when the session ends, and the F18A's registers are reset, which also locks it again); without them the two colours of the palette option. The F18A is detected at start: unlocked, status register 1 = >E0, then its registers reset; on a 9918 those writes land in registers that the menus set again. A write to VR57 while the F18A is unlocked locks it, so every unlock starts with VR50 >80 (unlocked: registers reset and locked; locked: ignored), then >1C twice: this way it works whatever state a previous program or a soft reset left.
- **Inverse (SGR 7, 27)**: in 80 columns the two colours of the position are swapped. In 64 columns the cell is inverted. In 40 columns every code 32–255 already has a glyph, so inverse uses the 49 codes never drawn (0–31, 127 and the empty places of the font): the space, the capitals, the digits and `. , : _ - ! ? / ( ) ' >` (no `;`: its place went to `_`, much more used in names). A lower-case letter in inverse shows as its capital in inverse, as on the terminals of the time; other characters show as they are (`ROM/inverse.py`).
- **Colours (SGR 30–37, 40–47, 39, 49, 1, 22, 0)**: 80 columns only; bold is the bright colour. In 40 and 64 columns they are read and ignored. Erasing uses the current colours.
- **Status row** (optional): the host, `ANSI 40x23`, `ANSI 40x26`, `ANSI 64x23`, `ANSI 80x25`, `PETSCII` or `VIEWDATA`, the connection time, `F9 MENU`; in the default colours. With it the BBS gets 23 rows in 40 and 64 columns.
- ANSI: cursor `A B C D G d`, `H`/`f`, `s`/`u` and `ESC 7`/`ESC 8`; erase `J` (0, 1, 2) and `K` (0, 1, 2); `ESC[6n` answered with `ESC[row;colR`; `ESC c` clears and resets the colours. Private sequences (`ESC[?…`) are read and ignored. Line wrap is deferred to the next character, as on a VT100.
- The cursor is a block drawn while no data arrives.

KSCAN restores VDP register 1 from >83D4 at every key (to undo the screen saver): the ROM puts its own value (text or bitmap mode) there, or the first key would switch the screen back to graphics mode.

### PETSCII (Commodore 64)

For the C64 BBSes, such as Retrocampus (`bbs.retrocampus.com`, port 6510). They speak raw TCP, so Type PETSCII sets Protocol RAW.

- **Screen**: 40 columns. With an F18A: 40-column text mode with 30 rows (R49 >40) and a colour byte for each position (R50 >02), 25 rows for the BBS as on the C64, the status row below, the 16 colours of the C64 in the F18A palette (put back at the end), black background. Without it, two colours and the choice of the Screen field: 40x27, in bitmap mode, gives the 25 rows of the C64 and the status row (BBS screens such as Retrocampus' main menu, drawn for 25 rows, stay whole); 40x24, in text mode, is faster but has 24 rows and no status row (the session menu borrows the last row), and a screen of 25 rows scrolls by one.
- **Characters**: the screen holds C64 screen codes, 0–127, and 128–255 for the same in reverse. Both sets of the C64 are made at the start of the session (`PFONT`, bank 2): letters, digits and signs from the menus' font, so they look like the rest of the terminal; the 64 graphics (lines, corners, quarters, blocks, checkerboards, suits) drawn for the 6-pixel cell in `ROM/special.py`, not copied from the Commodore character ROM. Codes 14 and 142 change set, and the whole screen changes with it, as on the C64.
- **Codes received**: printable 32–127 and 160–255 (made into screen codes); colours 5, 28, 30, 31, 129, 144, 149–159; reverse 18 / 146 (off at RETURN too); cursor 17 / 145 / 29 / 157; 19 HOME, 147 CLR; 13 and 141 RETURN; 20 DEL and 148 INST (the rest of the row moves); the rest is ignored. Writing in the last column goes on to the next row, and the screen scrolls, as on the C64.
- **Keys**: letters as the C64 sends them: in the upper-case set both cases send 65–90; in the lower-case set capitals send 193–218. ENTER 13, FCTN-S and FCTN-1 DEL (20), FCTN-2 INST (148), FCTN-E / X / D up, down, right (145, 17, 29), FCTN-4 CLR (147), FCTN-5 HOME (19), CTRL-A … CTRL-Z 1–26.
- The cursor is the character under it in reverse. The status row is written in screen codes.
- Transfers: XMODEM, raw (no IAC doubling).

### Viewdata (Prestel)

The British videotex: 40 × 24, the pages of Prestel and of the Viewdata BBSes still on line. The Italian Videotel of SIP was compatible with Prestel and CEPT, and Televideo (teletext) uses the same display: Charset IT gives the Italian characters of Televideo.

- **Screen**: 40 × 24; with an F18A the 8 colours of teletext (colour per position, as PETSCII) and the status row below; without it two colours, no status row.
- **The page**: kept as received in `VDBUF` (>C000), 40 × 24 bytes: >20–>7F characters, >00–>1F the serial attributes, which take a position on the screen. A row that changes is drawn again whole after each block received (`VDFLSH`), since an attribute acts from where it is to the end of its row:
  - colours of the letters (ESC A–G) and of the mosaics (ESC Q–W): from the next position;
  - background: black (`ESC \`), new (ESC ], the current colour), contiguous (ESC Y) and separated (ESC Z) mosaics, hold mosaics (ESC ^), conceal (ESC X): from their own position; release (ESC _): from the next;
  - an attribute shows as a space, or under hold as the last mosaic;
  - in mosaic mode the capitals (>40–>5F) stay letters;
  - flashing (ESC H, from the next position; ESC I steady, from its own): every half second the rows with a Flash attribute are drawn again, its characters as they are or as spaces;
  - double height is shown as normal text; conceal hides for good (there is no reveal key).
- Attributes come as ESC and a letter, or as the bytes >80–>9F; the 8th bit of the others (parity) is dropped.
- **Cursor**: BS, HT, LF, VT move it and wrap around the page (no scrolling: LF from the last row goes to the first); FF clears, CR, RS home; DC1 / DC4 show and hide it (hidden at first). Writing in the last column goes on to the next row.
- **Characters** (`VDFONT`, bank 2): >20–>7F from the menus' font with the national ones: UK `£ ← ½ → ↑ # – ¼ ‖ ¾ ÷` and a block, Italian `£ $ é ° ç → ↑ # ù à ò è ì` and a block; the mosaics computed, >80–>BF contiguous, >C0–>FF separated (2 × 3 blocks: 3 pixels wide, rows 3, 3 and 2).
- **Keys**: ENTER and `#` send `_` (>5F, the `#` key of Prestel), `*` as it is; FCTN-S, FCTN-D, FCTN-X, FCTN-E send BS, HT, LF, VT; CTRL-M sends CR.
- Telnet by default; RAW for the BBSes that speak plain TCP.

### File transfers: XMODEM, XMODEM-1K, YMODEM

FCTN-9 in a session, then D (download) or U (upload). The file name is asked on the status row, `DSK1.` at first, then the last one used: `DSKn.NAME`, a drive 1–9 and a name of 1–10 characters. While it runs the status row shows the blocks done; FCTN-9 stops it (CAN CAN CAN). At the end it says `Done.`, `Failed.` or `Cancelled.` with the blocks, and any key goes back to the session.

- **Download**: start the BBS's XMODEM send (CRC, checksum or 1K), then D. The ROM sends `C` (CRC) every 3 seconds; after four tries without an answer it switches to checksum (NAK). Blocks of 128 (SOH) and 1024 (STX) are both taken. If the file is on the disk already, it asks `Replace it? Y/N` and deletes it first.
  - A file that starts with a **TIFILES** header (what TI files on BBSes are) becomes a TI file of the type in the header: the header's fields (sectors, flags, records per sector, EOF offset, record length, records) are exactly those of subprogram >15 of the disk DSR ("file direct output", APEDSK99's DSR has it, as TI's), which creates the file, then gets its sectors one at a time. PROGRAM, DIS/VAR, INT/FIX…: all of them, with no buffer the size of the file.
  - Any other file becomes DIS/FIX 128, a record a 128 bytes; XMODEM pads the last block (with >1A), and the padding stays.
  - **YMODEM** is known by itself: a block 0 before the data (name and size) is ACKed and answered with `C`; after the file the ROM sends `C` again and ACKs the empty block 0 that ends the batch. The name typed on the TI is the one used.
- **Upload**: start the BBS's receive, then U. After the name the ROM asks the protocol, `X=XMODEM K=XMODEM-1K Y=YMODEM` (the BBS does not say which one it waits for: choose the same as there; FCTN-9 gives up). Subprogram >14 ("file direct input") gives the file's sectors and the fields of its header, and the ROM sends it as TIFILES, CRC or checksum as the receiver asks (`C` or NAK), waiting up to a minute for it:
  - XMODEM: blocks of 128;
  - XMODEM-1K: a block of 1024 (STX) where 4 sectors are left, blocks of 128 for the header and the last sectors; with a checksum receiver (NAK) only 128;
  - YMODEM: first a block 0 with the name (after `DSKn.`) and the size in decimal (128 + 256 × sectors: the TIFILES file), then XMODEM-1K, then at `C` an empty block 0.
- The tests take a file to the TI and back to the BBS in both block sizes, as YMODEM both ways and as XMODEM-1K, and compare it with the original byte by byte.

### PRINT SCREEN

FCTN-9 then P in a session: the BBS rows (not the status row) go to a DIS/VAR 80 file, one record a row, the spaces at the end off. The name is asked on the status row, `DSK1.SCREEN` at first, then the last one used; `PIO` prints it, with the APEDSKPR DSR (on the SD card and to FTP). The text is ASCII (`SCRLN`, bank 3), read from where each screen keeps its characters:

- 40 × 27, 40 × 25 COL: the shadow of the codes (>C000); 64 columns: `SH64` (>B000), a shadow kept for it by the character routine, the scroll and the clears; the text modes (40, F18A 40 and 80): the VDP name table; Viewdata: the page (`VDBUF`).
- ANSI through `T437` (`scrtab.py`): CP437 box drawing `- | +`, blocks and shades `#`, accented letters their letter, the Greek and the signs their nearest; in 40-column text mode (`T40`) the inverse codes stand for their letters.
- PETSCII through `TPET`: letters, digits and signs as they are (the lower-case set too), the line graphics `- | +`, the rest `#`; reverse as the letter.
- Viewdata: attributes a space, mosaics `#` (the capitals among them stay letters).

### HTTP download

**G** in the BBS list: a screen with the URL, `http://` and then `host[:port]/path` (port 80 by default; `http://` may be typed or not; up to 76 characters). ENTER downloads, FCTN-9 goes back to the list. Only plain HTTP: `https://` needs a cryptography out of reach of the TI and of the Arduino, so the ROM says so. Most of the web today redirects to https; the status line of an answer that is not 200 (a 301, a 404) is shown as it is.

- The file name is asked as for a download (`SAVE TO:`, `DSKn.NAME`; there already: `Replace it? Y/N`).
- The ROM connects with the network commands in raw TCP and sends `GET path HTTP/1.0` with `Host:`, then reads the status line, the headers, and the body until the server closes (`http.a99`, bank 2).
- The body is saved as an XMODEM download is (the same `XSTORE`): a TIFILES file keeps its type, any other becomes DIS/FIX 128.
- Only single files, on the mounted disk of the name typed (a disk that is full gives `Disk error.`). A **disk image** (a name ending in `.DSK` and `DSK` at bytes 13–15 of its sector 0) is not saved: `A disk image: not saved.` (A version wrote it over a whole disk, sector by sector; Fabrizio preferred not to touch mounted disks. Saving it as a file in the SD card's folder would take new firmware commands.)
- Before CONNECT the ROM writes the FD1771's Force Interrupt (>D0) to >5FF8: after a disk call the firmware may still be running the FD1771 command, and the network commands would be skipped. The firmware's CALLST is >FF when all went well.
- The test serves a TIFILES file, a text file and a disk image (refused, the disk unchanged) from a server on the PC, and checks a 404 and an https URL.

### Speed

Measured in the emulator: about 46,000 CPU cycles for a packet of 31 bytes in 40 columns (about 1,500 a byte, more when the screen scrolls), so about 2 KB a second at 3 MHz, twice 9600 baud, before the time the Arduino takes for each RECV (estimated 1–1.5 ms). KSCAN costs about 2,500 cycles and runs once a loop.

In 64 columns: about 125,000 cycles for a packet of 31 bytes (about 4,000 a byte), so about 750 bytes a second; a scroll copies 23 × 256 bytes through CPU RAM and adds about 390,000 cycles (0.13 s).

In 40 × 27 (bitmap, emulator): a scroll 7 frames (0.12 s; it was 16), clearing the screen 8 frames (it was 31). 40 × 25 COL writes the colour bytes too and scrolls both tables: a scroll 12 frames (it was 30), clearing 13 (it was 51).

In 80 columns (F18A): about 55,000 cycles for a packet of 31 bytes (each character writes its colour byte too: about 1,800 a byte, 1.7 KB a second); a scroll copies 24 rows of names and of colours, up to about 320,000 cycles (0.1 s).

XMODEM in the emulator: 896 bytes (a TIFILES file of 3 sectors, 7 blocks) in about 1.3 seconds, with blocks of 128 or 1K, sectors written on the disk included: about 700 bytes a second. On the hardware the Arduino's time for each RECV and for the SD card comes on top.


## APEDSK 4ADOS

The third entry of the TI menu: 4A DOS (Monty Schmidt, 1987) with the APEDSK99 commands, as built by [fablug-wq/4ADOS_APEDSK99](https://github.com/fablug-wq/4ADOS_APEDSK99) (`cart/menu`: its files are in `ROM/4ados/`). Its ROM is bank 8 of the cartridge, its GROM the cartridge's GROM. The entry (`ROM/grom.gpl`) selects bank 8 and goes on with 4A DOS's own start (the ADSK module to the 32K, the font, the screen). Q resets to the title screen, with bank 8 still selected: the menu is in the GROM, so the three entries are there all the same. ADSR works from it too (4A DOS starts again with the other DSR). Tested on the emulated console (`test_4ados`: SMAP, ADSR, Q, then the terminal and the commander) and on Fabrizio's console (ADSR, 2 December 2026).

## APEDSK COMMANDER

The fourth entry of the TI menu, in banks 4-7 of the same ROM: a two-panel manager for APEDSK99 (the SD card's folders and images on the left, the files of DSK1-3 on the right). It is described in [COMMANDER.md](COMMANDER.md).

## Testing

- `harness/cosim/`: **co-simulation**. The real sketch runs as a process (`firmware_server`) and is the firmware of an APEDSK99 card in an emulated TI-99/4A ([ti99-headless](https://github.com/fablug-wq/ti99-headless) 0.2.0 or later: js99er with the real console ROM and GROM). Every word the TI writes into >4000–>5FFF runs `loop()` once, as the GAL signals on the hardware (A15 = 0: once per word), and the TI waits meanwhile. So the real DSR (disks, CALLs) and the terminal commands run as on the machine, with the SD card and FTP server as folders and the network through the host. `test_cosim.py`: TI BASIC SAVE/OLD; `NETTEST` in Extended BASIC against the fake BBS (the Extended BASIC cartridge: `XB_CART`, or the one ti99-headless carries from 0.2.3, `cartridge("extended_basic")`). Last run on ti99-headless 0.2.3.
- `ROM/test_rom.py`: APEDSK TERMINAL in the co-simulation, 32 tests:
  - the list screen, the baseline of capitals, digits, lower case and accented capitals;
  - the popup: the fields (no `|`, no space or `:` in the host, digits in the port), the choices (no 80 columns without F18A, PETSCII → 40 and RAW), the buttons in inverse, no ERASE for a new BBS, FCTN-9, ENTER → CONNECT, no host;
  - a session: negotiation, ANSI and CP437 on screen, the ANSI test page with `ESC[6n`, the codes the keys send, FCTN-9 H;
  - 5000 bytes; the BBS hanging up; a refused connection (the popup stays);
  - local echo AUTO with a BBS that stops and restarts echoing; a plain TCP service (the fake BBS in raw mode, Protocol RAW) with Enter = CR LF and echo AUTO, then NO;
  - the list: SAVE in the popup, S (FCTN-9 writes nothing), the file's line with the settings, nothing read at start, L, opening, calling, changing and ERASE, a file that is not there (nothing lost);
  - a file of 1.0 and of 1.1 made with xdm99: the old options skipped, a host without port, the settings read, 50 BBSes kept of 54, scrolling down and up, the list full;
  - the options: palette, status row → NAWS 40×24, no QUIT there, not saved;
  - inverse in 40 columns (the codes and their patterns);
  - 64 columns: bitmap registers, NAWS 64×23, the ANSI page read back from the bitmap, inverse, scrolling, back to text mode;
  - 40 × 25 COL: the registers (colours >0000, patterns >2000), PETSCII colours and scrolling, ANSI SGR colours, the entry saved with `C40x25`, the VDP memory from >37D8 (the disk buffers) unchanged by the sessions;
  - 40 × 27: ANSI (the entry saved with `C40x27` and read back, NAWS 40×26, the ANSI page read back from the 6 × 7 cells, 41 lines scrolling under an intact status row, text mode after) and PETSCII (25 rows, DEL and INST, scrolling, the status row on row 25);
  - 80 columns with the F18A: registers, NAWS 80×25, the colour byte of each position (ANSI colours, bold, background, inverse), the ANSI page, scrolling, back to 40 columns; then two colours;
  - XMODEM: TIFILES download in blocks of 128 and 1K (the second time replacing the file), upload back, byte for byte the same; a plain file to DIS/FIX 128 and back; a file not there; a bad name; then over raw TCP (>FF not doubled);
  - no way out in a session (FCTN-=, no Q in the menu) in ANSI 80 and PETSCII, then FCTN+= from the list: the title screen identical, pixel by pixel, to the one at power-up;
  - PETSCII without F18A: the codes (reverse, graphics, pi, DEL, INST, cursor), the patterns, the lower-case set, the keys;
  - PETSCII with the F18A: 40-column text mode, the C64 colours of each position, the status row in screen codes, 25 rows scrolling;
  - Viewdata with the F18A over telnet: attributes, colours, background, contiguous and separated mosaics, capitals among mosaics, conceal, hold, an 8-bit attribute, the cursor wrapping, the UK characters, the keys; without F18A over raw TCP, the Italian characters, the menus' font back after;
  - XMODEM-1K and YMODEM (`YSEND`, `YRECV` of the fake BBS);
  - PRINT SCREEN in ANSI text mode, 64 columns, PETSCII 40 × 27 and Viewdata (the file read back with xdm99);
  - the HTTP download (above); Viewdata flashing text coming and going;
  - 40 × 25 COL scrolling: a PETSCII page moves up whole rows, the pixels and the colours together;
  - the firmware without the terminal commands (the ROM says it lacks them); no APEDSK99 in the box.

  `ROM/screenshots.py` makes `docs/screenshots/`.

  ```
  TI99HEADLESS=/path/to/ti99-headless XDT99=/path/to/xdt99 python3 ROM/test_rom.py -v
  ```

- `harness/run.sh`: compiles the sketch with g++ against mock hardware (DSR RAM array, SD card folder, Ethernet on host sockets with the 4-socket limit and the reset-on-first-`begin` behaviour, FTP folder, fixed NTP time) and runs `harness/test_terminal.cpp` against `harness/fake_bbs.py`, a fake telnet BBS. 31 checks; with the previous firmware 13 pass. Timing, SPI and the W5100 itself are not simulated.
- `harness/size.sh`: flash and RAM of the sketch without the IDE.
- On the hardware, before the ROM: an Extended BASIC program with 32K. `CALL INIT`, `CALL LOAD(24520, …)` to fill `CALLBF`, `CALL LOAD(24552, 112)` for CONNECT, then in a loop `CALL LOAD(24552, 114)` and `CALL PEEK(24520, N)`, `CALL PEEK(24521, …)` for RECV.

## Hardware test: `NETTEST`

A small Extended BASIC terminal to check the firmware on the real machine before the ROM exists. Source `TI/NETTEST.xb`, ready on the disk image `SD/DISKS/NETTEST.DSK` (tokenized with xdt99 `xbas99.py -c`, disk made with `xdm99.py`).

It does: a firmware check (CLOSE, then RECV with the >FE sentinel), CONNECT to the address you type, then a loop of keyboard → SEND and RECV → screen. Telnet: DO to WILL ECHO / WILL SGA, DONT / WONT to everything else (no TTYPE / NAWS: that is for the ROM). ESC sequences are skipped, characters outside 32–126 are dropped, lines wrap at 28 columns. FCTN-9 closes the connection. It counts the bytes received.

Steps:

1. Upload the sketch `Arduino/APEDSK99_012n` to the Arduino.
2. Copy `NETTEST.DSK` into the `DISKS` folder of the SD card.
3. Extended BASIC with 32K: `CALL MDSK(1,"NETTEST")`, then `RUN "DSK1.NETTEST"`.
4. At `HOST[:PORTA]?` type a BBS address, or the PC running the fake BBS: `python3 harness/fake_bbs.py 2323 0.0.0.0` on the PC, `192.168.1.x:2323` on the TI.

What to check:

- the firmware is recognised and CONNECT works, with a host name and with a dotted IP;
- the banner appears and what you type comes back as echo;
- the session survives other APEDSK99 network commands: press FCTN-4 (BREAK), run `CALL TIME`, then `CON`, and keep typing;
- `QUIT` on the fake BBS: the program reports the connection closed by the other side.

Extended BASIC handles a few dozen bytes per second, so `BIG` (5000 bytes) on the fake BBS takes a while: it checks the data still arrives complete, not the speed. The speed of the firmware itself needs the ROM, or a small assembly loop.
