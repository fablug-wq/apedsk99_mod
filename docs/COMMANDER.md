# APEDSK COMMANDER

A two-panel manager for APEDSK99 in the spirit of Norton Commander, in the same cartridge as APEDSK TERMINAL: the fourth entry of the TI menu (`4 FOR APEDSK COMMANDER`). It does what the APEDSK99 CALLs do (mount, protect, rename, delete images, FTP) and works on the files inside the images.

It needs the 32K expansion and APEDSK99 with either DSR (without the card: `The commander cannot start:` and why); the network commands of the terminal are not needed (only FTP uses the network), and Jochen Buur's original firmware 0.12s is enough (its SMAP lists the folders one a row, `NAME/`: read as well; `test_commander_original_firmware`). FCTN+= goes back to the title screen.

At the start `COMMANDER IS LOADING / PLEASE WAIT...` stays while the lists are read. The characters 32–126 are those of 4A DOS (`ROM/font4ados.py`: true lower case with descenders), loaded over the console's, and the inverse characters are made from them; the terminal keeps its own font.

**Every change is asked first**, `... ? Y/N` on the information row, Y goes on with `Please wait...`, any other key changes nothing: deleting, renaming, protecting, FTP put and get, a new image, moving and copying an image, pasting, the volume name, saving the favourites. The slow steps without a question (DSK 1/2/3, opening a folder or the root, mounting) show `Please wait...` too.

## The screen

| | |
|---|---|
| ![the root](screenshots/c01-root.png) | ![mounting](screenshots/c02-mount.png) |
| ![files marked](screenshots/c03-files.png) | ![a BASIC program](screenshots/c05-basic.png) |
| ![moving an image](screenshots/c09-move.png) | ![favourites](screenshots/c10-favourites.png) |
| ![a question](screenshots/c12-confirm.png) | ![the start](screenshots/c00-loading.png) |
| ![the filter](screenshots/c13-filter.png) | ![the actions](screenshots/c14-action.png) |

The screenshots come from `ROM/cmshots.py` (the emulated console, the disk images of the tests).

```
 APEDSK COMMANDER               AID Help
 1:GAMES1     2:TOOLS      3:-                 <- the images mounted on DSK1-3
╔ GIOCHI/ ═══╗┌ DSK2 TI-GAMES ─────────┐
║ ..         ║│[ ] PROG       PRG   2  │
║ GAMES1   2 ║│[x] README     D/V   2  │       <- [x]: marked
║ TOOLS      ║│[ ] RUNME      PRG   2  │
╚ 2 images ══╝└ 352 free ──────────────┘
 GAMES1    TI-GAMES   1S/SD                    <- the entry under the cursor, messages
──────────────────────────────────────────
 FCTN A-Action M-Move C-Copy N-New             <- the keys of the active panel
        ,/.-FTP F-Filter ENTER-Mount                    (FCTN, CTRL, the keys in inverse)
```

**Every key that changes something has FCTN or CTRL**, so a key typed by mistake does nothing; inside the boxes (favourites, the disk information, the actions) the plain letters stay. The modifier is written once a row; AID shows all the keys.

| Keys of both panels | |
|---|---|
| FCTN-S / FCTN-D | the left / right panel (the active one has a double frame) |
| FCTN-E / FCTN-X | up / down; with SHIFT a page (SHIFT is read from the keyboard, as KSCAN gives the same code) |
| FCTN-1 / 2 / 3 | DSK1-3 in the right panel |
| FCTN-H | the favourites |
| FCTN-R | change the DSR (below) |
| FCTN-I | the disk of the right panel: volume, image, sectors, files, protection; N changes the volume name |
| FCTN-9 | back to the root of the SD card; in questions, inputs and boxes it is ESC |
| AID, FCTN-= | the keys; quit |

**Left: the SD card.** At the root its folders (SMAP), in a folder `..` and its disk images (CDIR, LDIR), in alphabetical order, each with the DSK it is mounted on. The firmware has one level of folders under the root, names of at most 8 characters. ENTER opens a folder, `..` goes back to the root.

**Right: the files of DSK1, DSK2 or DSK3**, from the disk DSR's catalog: name, type, sectors, `P` protected. After a mount the right panel shows the disk just mounted.

## The images (left panel)

| Key | |
|---|---|
| ENTER | `Mount NAME? 1,2,3 disk, other key NO`: MDSK. An image already mounted: `NAME: image already mounted on DSKn`. On a folder: open it |
| FCTN-F | the filter: each letter or digit typed keeps only the entries whose name starts with what is typed (`Filter: GA_` on the information row; folders at the root too); FCTN-S takes the last one back, FCTN-4 (CLEAR) empties it; ENTER keeps the list so filtered for the other keys, ENTER with nothing typed or FCTN-9 shows all of it again |
| FCTN-A | the actions on the image, in a box (FCTN-E/X, ENTER; FCTN-9 back): Delete (RDSK; a mounted image is named in the question), Rename (NDSK: mounted; the TI volume name becomes the new name, as with CALL NDSK; then mounted again), Protect / unprotect (PDSK / UDSK: mounted) |
| FCTN-, | send to the FTP server (FPUT); the key with `<` |
| FCTN-. | get from the FTP server (FGET): the name typed; an image of that name in the folder: overwrite, Y/N; the key with `>` |
| FCTN-N | a new image: `BLANK.DSK` (an empty, unprotected image kept on the FTP server) is fetched, mounted on the disk chosen, renamed (NDSK) and mounted again |
| FCTN-M, FCTN-C | move / copy the image to another folder (it must be mounted; not a protected image) |

**Move and copy** go through the FTP server, the only way the firmware has to write a file in another folder:

1. the volume name is kept (from LDIR);
2. NDSK renames the image to TEMP, FPUT sends it (on the server there is only ever `TEMP.DSK`);
3. in the other folder: an image of the same name, after Y, is deleted (RDSK); FGET TEMP;
4. there: MDSK TEMP, NDSK the name, MDSK, and the volume name written back to sector 0 (subprogram >10);
5. last: move deletes TEMP from the first folder (RDSK); copy gives it back its name and volume.

If a step fails, the image in the first folder gets its name and volume back and nothing is deleted. A `TEMP.DSK` in either folder, a protected image of the same name there, or the names TEMP and BLANK stop it before it starts. The DSK stays mounted on the image moved, in its new folder.

## The files (right panel)

| Key | |
|---|---|
| ENTER, SPACE | `[x]` on the file, the cursor down; CTRL-A all, or none |
| CTRL-C | the marked files (or the cursor's) to the clipboard |
| CTRL-X | the same, cut: the paste moves them (`Move n files to DSKn? Y/N`), each file deleted from its disk once copied; one not copied (an error, N to overwrite) or protected stays |
| CTRL-V | paste on this disk: not on the same disk; a file there already: overwrite, Y/N; the space checked first. If the disk of the copy has another image now, the clipboard is emptied: copy again |
| CTRL-D | delete, after Y (the protected ones are not) |
| CTRL-R | rename the cursor's file (subprogram >13) |
| CTRL-P | protect / unprotect each marked file (subprogram >12) |
| CTRL-SPACE | view: see below |
| CTRL-L | print the viewer's lines to `PIO` (the APEDSKPR DSR, FCTN-R to change to it: to the SD card and FTP; the standard DSR: `No such device.`) |
| CTRL-ENTER | run an E/A 5 program |

CTRL with ENTER and SPACE is read from the keyboard: KSCAN gives the plain codes.

Files are copied 16 sectors at a time through the VDP with the subprograms >14 and >15 (as 4A DOS and XMODEM do), so every type keeps its type.

**The viewer (CTRL-SPACE)** keeps up to 16K of the file:

- DIS/FIX, DIS/VAR: the records as text;
- PROGRAM: a TI BASIC / Extended BASIC program is listed from its line table (the 8-byte header: the XOR of the line table's two ends, then the ends and the top); anything else in hexadecimal. A DIS/VAR 163 file of program lines (MERGE) is listed too;
- INT/FIX, INT/VAR (also the long Extended BASIC programs, INT/VAR 254): hexadecimal.

H switches to hexadecimal and back (the key row says the other mode: `H-HEX`, `H-TXT`); FCTN-E / FCTN-X scroll a line, with SHIFT a page; FCTN-9 goes back.

**Running (CTRL-ENTER)** first tells what the file is and asks `Run EA5 file NAME? Y/N` or `Run EA3 file NAME? Y/N`; anything else: `Not a program to run.` (a BASIC program: `A BASIC program: run it from BASIC.`). `Loading...` stays on the message row meanwhile.

- **E/A 5** (PROGRAM with the 6-byte header): `NAME`, then the next file (the last character + 1) while its flag says so, each read whole into the VDP (33 sectors at most) and copied to its address; nothing of the 32K is used while loading, as the program may fill it.
- **E/A 3** (DIS/FIX 80 object code, normal or compressed, as the TI Assembler or xas99 write it): relocatable code from >A000, a module after the other; absolute code only in >A000->FFFF (the commander's variables and stack are in >2000->3FFF: a file loading there is refused). REFs are resolved against the file's DEFs and VSBW, VMBW, VSBR, VMBR, VWTR, KSCAN, which the commander copies to >2000 (workspace >20BA, as the Editor/Assembler's) just before the start; any other REF (DSRLNK, GPLLNK...) is named and the program is not run. The start: tag 1 or 2, else the DEF `START`, else the first DEF.

Then the screen as the Editor/Assembler leaves it (graphics mode, the standard characters) and the start. A load that fails says so; a key gives the commander again.

## Changing the DSR (FCTN-R)

The name of the DSR file on the SD card is typed, without `.DSR` (`APEDSKPR` for the printer, `APEDSK99` back): no DSR name is in the ROM. The firmware runs ADSR: a name not found gives `DSR not found.` and nothing changes. Found, the firmware keeps it and restarts through its watchdog. From that reset to the start of its `setup()` its pins float, so the card's RAM (the DSR and the 32K) is out of reach; `setup()` then halts the TI, loads the DSR and lets it go. TI BASIC lives through this because by then it runs from the console; a program that keeps touching the card in those milliseconds stops. So after the command the commander runs only from its ROM (bank 7), with the workspace in the scratchpad, interrupts off and the VDP's frame flag as its clock, and touches nothing of the card for 3 seconds; then it waits for the DSR's >AA and starts again from the beginning. The restart brings back what the firmware has at power-on: the default images on DSK1–3 and the default folder, as after `CALL ADSR` in BASIC. The emulated console does not model the floating pins: the sequence is tested (`test_commander_dsr`), the hardware not yet.

## The favourites (FCTN-H)

A list of images to mount at once, in `DSK1.APEFAV` (DIS/VAR 80, a record each: `FOLDER/NAME n`), read when the commander starts. In the box: ENTER mounts (CDIR there, MDSK, CDIR back), A adds the image under the left cursor (the disk asked), D deletes, S saves to `DSK1.APEFAV`, FCTN-9 back.

## Limits

- SMAP gives 14 characters of a mounted image's `FOLDER/NAME`: a longer one is matched by its first 14.
- LDIR lists every file of a folder: a file that is not a disk image shows as one.
- The catalog: 127 files; the left panel: 180 images (in the 32K's low part, >2D80->3E5F, where the terminal keeps its BBS list); 48 folders.
- Tested on the emulated console with the real firmware and DSR (`ROM/test_rom.py`, `test_commander_*`). On Fabrizio's console (2 December 2026): the DSR change, SHIFT with FCTN-E/X, CTRL with ENTER and SPACE, an E/A 3 program, moving and copying an image and a new image (BLANK) through FTP.

## How it is made

Banks 4-7 of the cartridge ROM:

| Bank | File | |
|---|---|---|
| 4 | `cmdr.a99`, `cinv.a99`, `cmd_*.a99` | the screen, the panels, the lists (SMAP, LDIR, the catalog), mounting, the routines and texts the other banks use |
| 5 | `cmdv.a99`, `cmv_*.a99` | the viewer, printing, running E/A 5, the help |
| 6 | `cmimg.a99`, `cmi_*.a99` | the image commands and their questions |
| 7 | `cmfile.a99`, `cmf_*.a99`, `cm4dos.a99`, `cinv7.a99` | the file commands, the disk information, the favourites, the start (the 4A DOS font, the inverse characters) |

The texts come from `cmtext.py` (English; the Italian ones are kept but no longer built). The user manual of the cartridge: [MANUAL.md](MANUAL.md). Banks 6 and 7 call the routines of bank 4 through two short routines that are the first bytes of banks 4, 6 and 7, so they are at the same address in each: `BL @C6FH / DATA routine` calls one and comes back, `BL @C6GO / DATA >6008, routine` jumps to it. The strings stay in bank 4 and only bank 4's routines read them. Bank 5 is called with `FARX` from the shared code.

The APEDSK99 commands are written straight to `ACOMND` (with the FD1771 at rest, `>D0` in `WCOMND`); the lists (SMAP, LDIR) are read a row at a time, `INC @RDINT` asking for the next, until `CALLST` is `>F0`, as the CALLs of the DSR and the 4A DOS module do.
