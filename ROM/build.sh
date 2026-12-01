#!/bin/sh
# Builds the 64K cartridge ROM (eight 8K banks, non-inverted: the Classic99 /
# FinalGROM99 / ti99-headless name ends in 8) from apeterm.a99:
#   build.sh           APETERM8.bin    English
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
    OUT=APETERM8.bin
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
open(name, "wb").write(out)
PY
rm -rf "$W"
