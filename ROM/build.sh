#!/bin/sh
# Builds the 128K cartridge ROM (8K banks, non-inverted; banks 0-7 from apeterm.a99,
# bank 8 4A DOS APEDSK's) and its GROM (4A DOS's with the menu of grom.gpl):
#   build.sh           APETERMC.bin + APETERMG.bin   English (FinalGROM 99: a mixed
#                      image is C + G, 8 characters at most; the C file is banked)
#   build.sh it [out]  APETERMI8.bin   Italian (-D ITALIAN), or the file out
#   build.sh debug     APEDBG8.bin     English, -D DEBUG: under the title of the
#                      list PATBAS, COLM, PFONT and SPINIT calls, the sum of the
#                      font kept and the first word of its A (for real hardware)
# Needs xdt99's xas99.py: XDT99 = its folder (default: xas99.py on the PATH).
set -e
cd "$(dirname "$0")"
XAS=${XDT99:+$XDT99/}xas99.py
XAS=$(command -v $XAS || echo $XAS)
python3 font.py > font.a99
python3 font64.py > font64.a99
python3 inverse.py 0 > inv0.a99
python3 inverse.py 1 > inv1.a99
python3 inverse.py 1 | sed 's/^INVMAP/CMINVM/; s/^\* inv1.a99/* cinv.a99 (bank 4)/' > cinv.a99
python3 inverse.py 0 | sed 's/^INVPR/CMINVP/; s/^\* inv0.a99/* cinv7.a99 (bank 7)/' > cinv7.a99
python3 font4ados.py > cm4dos.a99
for l in en it; do
    python3 cmtext.py 4 $l > cmd_$l.a99
    python3 cmtext.py 5 $l > cmv_$l.a99
    python3 cmtext.py 6 $l > cmi_$l.a99
    python3 cmtext.py 7 $l > cmf_$l.a99
done
python3 special.py > special_font.a99
python3 scrtab.py > scrtab.a99
W=$(mktemp -d)
if [ "$1" = it ]; then
    OUT=${2:-APETERMI8.bin}
    python3 "$XAS" -R -b -q -D ITALIAN -o "$W/r.bin" apeterm.a99
elif [ "$1" = debug ]; then
    OUT=${2:-APEDBG8.bin}
    python3 "$XAS" -R -b -q -D DEBUG -o "$W/r.bin" apeterm.a99
else
    OUT=APETERMC.bin
    python3 "$XAS" -R -b -q -o "$W/r.bin" -L apeterm.lst apeterm.a99
fi
python3 - "$W" "$OUT" <<'PY'
import os, sys
w, name = sys.argv[1], sys.argv[2]
out = b""
for bank in range(8):
    d = open(os.path.join(w, "r_b%d.bin" % bank), "rb").read()
    assert len(d) <= 8192, "%s bank %d too large: %d bytes" % (name, bank, len(d))
    print("%s bank %d: %d bytes used, %d free" % (os.path.basename(name), bank, len(d), 8192 - len(d)))
    out += d + b"\xff" * (8192 - len(d))
# bank 8: 4A DOS APEDSK's ROM; 9-15 empty (128K: FinalGROM 99 takes powers of two)
d = open("4ados/4ADOSC.BIN", "rb").read()
assert len(d) == 8192
out += d + b"\xff" * (7 * 8192)
open(name, "wb").write(out)
PY
# the GROM: 4A DOS's, with the menu of grom.gpl (START, STARTC from the listing)
if [ -z "$1" ]; then
    GA=${XDT99:+$XDT99/}xga99.py
    GA=$(command -v $GA || echo $GA)
    eval $(python3 -c 'import sys
for l in open("apeterm.lst"):
    f = l.split()
    if len(f) > 4 and f[4] in ("START", "STARTC"):
        print("%s=%d" % (f[4], int(f[1], 16)))')
    python3 "$GA" -q -D START=$START STARTC=$STARTC -o "$W/g.bin" grom.gpl
    python3 - "$W/g.bin" "${OUT%C.bin}G.bin" <<'PY'
import sys
g = bytearray(open("4ados/4ADOSG.BIN", "rb").read())
menu = open(sys.argv[1], "rb").read()
assert not any(g[0x780:0x780 + len(menu)]), "the GROM's free space is not free"
g[0x780:0x780 + len(menu)] = menu
g[6:8] = (0x6780).to_bytes(2, "big")                 # the program list
open(sys.argv[2], "wb").write(g)
print("%s: %d bytes, the menu at >6780 (%d bytes)" % (sys.argv[2], len(g), len(menu)))
PY
fi
rm -rf "$W"
