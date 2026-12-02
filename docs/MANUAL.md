# APEDSK99 Cartridge – User Manual

2 December 2026

## The cartridge

One cartridge for the TI-99/4A with an APEDSK99 card holds three programs: a terminal for telnet BBSes, 4A DOS with the APEDSK99 commands, and a two-panel manager for the SD card's disk images. Choose them from the TI menu:

```
    PRESS
    1 FOR TI BASIC
    2 FOR APEDSK TERMINAL
    3 FOR APEDSK 4ADOS
    4 FOR APEDSK COMMANDER
```

| Entry | What it does | Needs |
| --- | --- | --- |
| APEDSK TERMINAL 1.2 | Telnet and raw TCP BBSes: ANSI, PETSCII (Commodore 64), Viewdata (Prestel); XMODEM, XMODEM-1K, YMODEM; HTTP download; PRINT SCREEN | 32K; APEDSK99 with the network firmware (APEDSK99_012n) and its W5100 Ethernet shield |
| APEDSK 4ADOS | 4A DOS 1.0 (Monty Schmidt, 1987), a command line for disks, with the APEDSK99 commands (SMAP, MDSK, LDIR, ADSR...) | 32K; APEDSK99 |
| APEDSK COMMANDER | A Norton Commander for APEDSK99: SD folders and images on the left, the files of DSK1-3 on the right; mount, copy, move, FTP, view, run | 32K; APEDSK99 (Jochen Buur's original firmware 0.12s is enough; FTP needs the network) |

The cartridge is two files: a 128K bank-switched ROM, `APETERMC.bin`, and a GROM, `APETERMG.bin`. Both are needed: the menu lives in the GROM.

All three programs work with either APEDSK99 DSR: the standard one (`APEDSK99.DSR`) or the printer one (`APEDSKPR.DSR`, which adds the `PIO` printer that writes to the SD card and sends the file by FTP). Printing from the terminal or the commander needs APEDSKPR.

## Installing

1. Copy `APETERMC.bin` and `APETERMG.bin` to the FinalGROM 99 SD card, side by side, with these names. The FinalGROM 99 pairs a mixed image by its root name (8 characters at most): the `C` file is the ROM (banked, non-inverted), the `G` file the GROM. A ROM named with `8` would be taken as a separate image, and the GROM alone would start 4A DOS without its ROM. Emulators load the same pair (Classic99 and others find the `G` file next to the `C` file).
2. On the APEDSK99 SD card keep the DSRs in the root: `APEDSK99.DSR` and, for printing, `APEDSKPR.DSR`. The terminal also needs the `APEDSK99_012n` firmware on the Arduino and the network settings in `ACFG.DSK`; the commander's FTP commands use the FTP server of the same file.
3. Power on with the 32K expansion and APEDSK99 in the box, then choose an entry from the TI menu.

Without APEDSK99 the terminal and the commander say so (`The terminal cannot start:` / `The commander cannot start:` and the reason) and write nothing to the card; any key goes back to the title screen. With older firmware the terminal says it has no network; the commander starts all the same.

The files come from the repository [fablug-wq/apedsk99_mod](https://github.com/fablug-wq/apedsk99_mod), folder `ROM/`. `ROM/build.sh` rebuilds them with xdt99.

## APEDSK TERMINAL

The terminal calls BBSes over the network of APEDSK99's Ethernet shield. It starts with an empty BBS list; nothing is read from disk until you load a list.

### The BBS list

| Key | Does |
| --- | --- |
| FCTN-E / FCTN-X | choose a BBS (up to 50, 15 on screen) |
| ENTER | the connection popup for the chosen BBS |
| N | the popup, empty: a new BBS |
| L / S | load / save the whole list; the file name is asked, `DSK1.APENET` at first |
| O | options: palette, status row, ANSI colours in 80 columns |
| G | HTTP download of a file (`http://` only) |
| FCTN-= | quit (the only way out) |

### The connection popup

Fields: Name, Host, Port (23 if empty), Type, Screen, Echo, Enter, Protocol, Charset. FCTN-E / FCTN-X move between fields; FCTN-S / FCTN-D or SPACE change a `< ... >` value. The buttons at the bottom: CONNECT, SAVE (into the list), ERASE, BACK. ENTER in a field jumps to CONNECT, so N, a host, ENTER, ENTER calls a BBS without saving it. FCTN-9 closes the popup and keeps nothing.

| Type | Screens | Protocol |
| --- | --- | --- |
| ANSI | 40x24 text, 40x27 two-colour, 40x25 colour, 64x24; 80x25 with 16 colours on an F18A | telnet |
| PETSCII (Commodore 64) | 40x24, 40x27, 40x25 colour; 40 columns, 25 rows, 16 colours on an F18A | raw TCP |
| Viewdata (Prestel) | 40x24; teletext colours on an F18A; Charset IT gives the Italian characters of Televideo | telnet |

### In a session

What you type goes to the BBS. FCTN-9 opens the session menu on the status row: H hangs up, D downloads, U uploads, P is PRINT SCREEN, any other key carries on.

- **Downloads** (D): XMODEM with CRC or checksum, 128 or 1K blocks, and YMODEM, recognised by themselves. A TIFILES file keeps its TI type; any other file becomes DIS/FIX 128.
- **Uploads** (U): the file is sent as TIFILES; you choose XMODEM, XMODEM-1K or YMODEM to match the BBS.
- **PRINT SCREEN** (P): the BBS rows go to a DIS/VAR 80 file, `DSK1.SCREEN` at first; `PIO` prints them with the APEDSKPR DSR.
- **HTTP** (G in the list): plain `http://` only; a TIFILES file keeps its type, a disk image is refused.

In ANSI sessions FCTN-S sends BS, FCTN-1 DEL, FCTN-7 (AID) ESC, FCTN-E / X / D the cursor keys, CTRL-A to CTRL-Z the control codes. PETSCII and Viewdata map the keys as the C64 and Prestel do.

The full reference, with every screen mode and the file format of the list: [BBS-terminal.md](BBS-terminal.md).

## APEDSK 4ADOS

4A DOS 1.0 (Monty Schmidt, 1987) is a command line for the TI's disks: DIR, COPY, DEL, RENAME, PROTECT, TYPE, BATCH files and more. This is the FinalGROM 99 version by Tursi and JediMatt42 with the APEDSK99 commands added by the project [4ADOS_APEDSK99](https://github.com/fablug-wq/4ADOS_APEDSK99). The prompt is `DSK1.>`.

| Command | Does |
| --- | --- |
| `SMAP` | the images mounted on DSK1-3 and the SD card's folders |
| `LDIR` | the images in the current folder |
| `CDIR NAME` | change the current folder |
| `MDSK n NAME` | mount the image NAME on DSKn |
| `NDSK n NAME` | rename the image mounted on DSKn |
| `RDSK NAME` | delete an image from the SD card |
| `PDSK n` / `UDSK n` | protect / unprotect DSKn |
| `LDSK [n]` | list the files of DSKn |
| `FGET NAME` / `FPUT NAME` | get / send an image from / to the FTP server |
| `ADSR NAME` | load `NAME.DSR` and start 4A DOS again |
| `PCLS` | close the APEDSKPR printer and send the printout by FTP |
| `TIME`, `ACFG`, `ARST`, `AHLP` | time from NTP, network settings, reset, APEDSK99's help |

Names are 1 to 8 characters, without quotes. `ADSR` holds the screen for about a second while the Arduino reloads the DSR, then 4A DOS starts from the beginning; a name that is not on the SD card gives `DSR not found`.

`Q` leaves 4A DOS: the console resets to the title screen, and the menu shows all four entries again.

## APEDSK COMMANDER

The commander shows the SD card on the left and the files of a mounted disk on the right. It does what the APEDSK99 CALLs do (mount, protect, rename, delete images, FTP) and works on the files inside the images. At the start `COMMANDER IS LOADING / PLEASE WAIT...` stays while the lists are read; the characters are those of 4A DOS.

```
 APEDSK COMMANDER               AID Help
 1:GAMES1     2:TOOLS      3:-
╔ GIOCHI/ ═══╗┌ DSK2 TI-GAMES ─────────┐
║ ..         ║│[ ] PROG       PRG   2  │
║ GAMES1   2 ║│[x] README     D/V   2  │
║ TOOLS      ║│[ ] RUNME      PRG   2  │
╚ 2 images ══╝└ 352 free ──────────────┘
 GAMES1    TI-GAMES   1S/SD
──────────────────────────────────────────
 FCTN A-Action M-Move C-Copy N-New
        ,/.-FTP F-Filter ENTER-Mount
```

Row 1 shows the images mounted on DSK1-3. The row above the keys shows the entry under the cursor, the messages and the questions. The two rows at the bottom list the keys of the active panel; AID shows them all.

**Every key that changes something needs FCTN or CTRL**, so a key typed by mistake does nothing. **Every change is asked first** (`... ? Y/N`): Y goes on with `Please wait...`, any other key changes nothing. FCTN-9 works as ESC in questions, inputs and boxes.

### Left panel: the SD card

At the root, the folders; in a folder, `..` and the disk images, in alphabetical order, with the DSK each is mounted on (up to 180 images a folder).

- **ENTER** opens a folder, or asks `Mount NAME? 1,2,3 disk, other key NO`. An image already mounted says on which DSK.
- **FCTN-F, the filter**: each letter or digit typed keeps only the names that start with it (`Filter: GA_`). FCTN-S takes the last letter back, FCTN-4 empties the filter; ENTER keeps the filtered list for the other keys; ENTER with nothing typed, or FCTN-9, shows everything again.
- **FCTN-A, actions**: a box with Delete, Rename, Protect. Choose with FCTN-E/X and ENTER. Rename also changes the TI volume name.
- **FCTN-M / FCTN-C**: move or copy the mounted image to another folder. The image goes through the FTP server as `TEMP.DSK` and keeps its name and volume. The original is deleted last, only after everything else worked. Protected images are refused.
- **FCTN-, / FCTN-.** (the keys with `<` and `>`): send the image to the FTP server / get one by name.
- **FCTN-N**: a new image, from `BLANK.DSK` kept on the FTP server, renamed and mounted.

`BLANK.DSK` and `TEMP.DSK` for the FTP server are in the repository's `FTP/` folder.

### Right panel: the files of DSK1-3

FCTN-1, 2, 3 show DSK1, DSK2, DSK3. ENTER or SPACE mark a file `[x]`; CTRL-A marks all, or none.

- **CTRL-C copy, CTRL-X cut, CTRL-V paste**: choose another disk, paste. The space is checked first; a file already there is asked about; pasting on the same disk is refused. If the source disk gets another image in between, the clipboard is emptied. A cut file is deleted from its disk only after it is copied.
- **CTRL-D delete, CTRL-R rename, CTRL-P protect / unprotect.**
- **CTRL-SPACE view**: a text file as text, a BASIC or Extended BASIC program as a listing, anything else in hexadecimal. H switches between hexadecimal and text (the key row says `H-HEX` or `H-TXT`). FCTN-E/X scroll, with SHIFT a page.
- **CTRL-L print** the file to `PIO` (APEDSKPR DSR).
- **CTRL-ENTER run**: `Run EA5 file NAME? Y/N` for an Editor/Assembler option 5 program, `Run EA3 file NAME? Y/N` for object code (option 3). A BASIC program says to run it from BASIC.
- **FCTN-I** (both panels): the disk's volume, image, sectors, files, protection; N renames the volume.

### Favourites, DSR, root

- **FCTN-H, favourites**: a box of images to mount at once. A adds the image under the cursor, D deletes, S saves the list to `DSK1.APEFAV`, ENTER mounts.
- **FCTN-R, change the DSR**: type the name without `.DSR` (`APEDSKPR` for the printer, `APEDSK99` back). The commander waits off the card for 3 seconds while the Arduino reloads, then starts again. The images mounted go back to the defaults, as after `CALL ADSR`.
- **FCTN-9** goes back to the root of the SD card.

### Running programs

- **E/A 5**: the PROGRAM file and the ones after it (the last letter + 1) load through the VDP, so the whole 32K is free for the program.
- **E/A 3**: DIS/FIX 80 object code, normal or compressed. Relocatable code loads from >A000, absolute code only in >A000->FFFF. The program can REF VSBW, VMBW, VSBR, VMBR, VWTR and KSCAN, which the commander puts at >2000 as the Editor/Assembler does. Any other REF (DSRLNK, GPLLNK...) is named and the program is not run. The start is tag 1/2, else the DEF `START`, else the first DEF.

The design and the internals: [COMMANDER.md](COMMANDER.md).

## Commander keys at a glance

| Where | Key | Does |
| --- | --- | --- |
| Everywhere | FCTN-S / FCTN-D | left / right panel |
| Everywhere | FCTN-E / FCTN-X | up / down; with SHIFT a page |
| Everywhere | FCTN-1 / 2 / 3 | DSK1 / DSK2 / DSK3 on the right |
| Everywhere | FCTN-H | favourites |
| Everywhere | FCTN-R | change the DSR |
| Everywhere | FCTN-I | disk information |
| Everywhere | FCTN-9 | the SD root; ESC in questions and boxes |
| Everywhere | AID / FCTN-= | the keys / quit |
| Left | ENTER | open a folder, mount an image |
| Left | FCTN-F | filter (then FCTN-S, FCTN-4, FCTN-9, ENTER) |
| Left | FCTN-A | delete, rename, protect the image |
| Left | FCTN-M / FCTN-C | move / copy the image to a folder |
| Left | FCTN-, / FCTN-. | send to / get from FTP |
| Left | FCTN-N | new image |
| Right | ENTER, SPACE | mark `[x]` |
| Right | CTRL-A | mark all / none |
| Right | CTRL-C / X / V | copy / cut / paste |
| Right | CTRL-D / R / P | delete / rename / protect |
| Right | CTRL-SPACE | view |
| Right | CTRL-L | print to PIO |
| Right | CTRL-ENTER | run (E/A 5 or E/A 3) |
| Viewer | H | hexadecimal / text |
| Viewer | FCTN-E / X (+SHIFT) | a line (a page) |

## Limits and troubleshooting

| Symptom | Cause, what to do |
| --- | --- |
| The menu shows only TI BASIC, or 4A DOS shows random characters and stops | The ROM and the GROM were not loaded as one image: the files must be `APETERMC.bin` and `APETERMG.bin`, side by side. |
| `The terminal cannot start:` | No APEDSK99 card, or firmware without the network commands. The commander and 4A DOS still work with the older firmware. |
| A key seems lost after `Please wait...` | The TI was still reading the disk; press it again when the message is gone. |
| An image is missing in the left panel | More than 180 images in the folder. Files with names longer than 8 + 3 characters cannot be read by the firmware. |
| `Unknown REF` when running an E/A 3 file | The program needs an Editor/Assembler routine the commander does not provide (DSRLNK, GPLLNK...). Run it from the Editor/Assembler. |
| `It loads below >A000` | The E/A 3 program has absolute code in the low 32K, where the commander lives. |
| Printing says `No such device.` | The standard DSR has no `PIO`: change to APEDSKPR with FCTN-R in the commander, `ADSR APEDSKPR` in 4A DOS, or `CALL ADSR("APEDSKPR")` in BASIC. |
| After a DSR change DSK1-3 show the default images | The Arduino restarts and mounts its defaults; mount your images again. |

Other limits: SMAP reports 14 characters of a mounted image's `FOLDER/NAME`; the catalog holds 127 files; folders are one level deep under the root, with names of up to 8 characters. The terminal's HTTP download takes plain `http://` only.

What has been tested: everything on the emulated console with the real firmware and DSRs (42 tests, with both DSRs). On real hardware (TMS9918, W5100, FinalGROM 99): terminal 1.0 and 1.1 (Retrocampus BBS); the cartridge loaded as `APETERMC.bin` + `APETERMG.bin`; in the commander the DSR change, SHIFT with FCTN-E/X, CTRL with ENTER and SPACE, running an E/A 3 program, moving and copying an image to another folder and making a new one through FTP; in 4A DOS, `ADSR`.
