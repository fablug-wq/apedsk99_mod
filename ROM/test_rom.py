"""
APEDSK TERMINAL tests: the cartridge on the real console ROM and GROM (ti99-headless),
APEDSK99 as a co-simulated card (the real DSR and firmware, harness/cosim), the
fake telnet BBS (harness/fake_bbs.py).

    TI99HEADLESS=/path/to/ti99-headless XDT99=/path/to/xdt99 python3 ROM/test_rom.py -v
"""
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import http.server
import functools
import shutil
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "harness", "cosim"))
import test_cosim as tc                                     # noqa: E402

th = tc.th
ROM = os.path.join(HERE, "APETERMC.bin")                    # English, 128K banked (+ its G)
HOST = "127.0.0.1:%d" % tc.BBS_PORT


def rows(m):
    return [r.rstrip() for r in m.screen_text()]


def power_on(*args, **kw):
    """a console whose 32K holds random bytes, as a real one does at power-up
    (the emulator clears it): nothing may rely on it being 0. APEDSK_RAM_SEED
    picks the bytes (1 by default)"""
    if args and str(args[0]).endswith("8.bin") and "grom" not in kw:
        g = str(args[0])[:-5] + "G.bin"                        # its GROM: the menu, 4A DOS
        if os.path.exists(g):
            kw["grom"] = g
    m = th.Machine(*args, **kw)
    rnd = random.Random(int(os.environ.get("APEDSK_RAM_SEED", "1")))
    m.poke(0x2000, bytes(rnd.randrange(256) for _ in range(0x2000)))
    m.poke(0xA000, bytes(rnd.randrange(256) for _ in range(0x6000)))
    return m


sys.path.insert(0, HERE)
import font64                                               # noqa: E402
import inverse                                              # noqa: E402
sys.path.insert(0, os.path.join(REPO, "harness"))
import fake_bbs                                             # noqa: E402,F811
_NIB, _NIBI = {}, {}
for _code, _g in enumerate(font64.table()):
    if 32 <= _code < 127 or _code >= 176:
        _NIB.setdefault(tuple(b >> 4 for b in _g), _code)
        _NIBI.setdefault(tuple(15 - (b >> 4) for b in _g), _code)


def inverse64(m, r):
    """row r of the 64-column screen: the characters drawn in inverse, '.' elsewhere"""
    pat = m.vram(r * 256, 256)
    out = ""
    for c in range(64):
        base = (c >> 1) * 8
        cell = tuple((pat[base + y] >> (0 if c & 1 else 4)) & 15 for y in range(8))
        code = _NIBI.get(cell)
        out += chr(code) if code is not None and code < 127 and cell != (15,) * 8 else "."
    return out


def rows80(m):
    """the 80-column screen of the F18A: 30 rows of names at >0000"""
    v = m.vram(0, 2400)
    return ["".join(chr(b) if 32 <= b < 127 else "\u00b7" for b in v[r * 80:r * 80 + 80]).rstrip()
            for r in range(30)]


def attr80(m, r, c):
    return m.vram(0x2800 + r * 80 + c, 1)[0]


def attr40(m, r, c):
    """40 columns on the F18A (PETSCII, Viewdata): the colour byte of a position"""
    return m.vram(0x2800 + r * 40 + c, 1)[0]


def wait80(m, text, max_frames=900, step=10):
    for _ in range(max_frames // step):
        if any(text in r for r in rows80(m)):
            return
        m.frames(step)
    raise AssertionError("%r not on the 80-column screen: %s" % (text, [r for r in rows80(m) if r]))


def rows64(m):
    """the 64-column bitmap screen as text: each 4 x 8 cell matched against the font"""
    pat = m.vram(0, 0x1800)
    out = []
    for r in range(24):
        line = []
        for c in range(64):
            base = r * 256 + (c >> 1) * 8
            cell = tuple((pat[base + y] >> (0 if c & 1 else 4)) & 15 for y in range(8))
            code = _NIB.get(cell)
            line.append("?" if code is None else (chr(code) if code < 127 else "\u00b7"))
        out.append("".join(line).rstrip())
    return out


def wait64(m, text, max_frames=900, step=10):
    for _ in range(max_frames // step):
        if any(text in r for r in rows64(m)):
            return
        m.frames(step)
    raise AssertionError("%r not on the 64-column screen: %s" % (text, [r for r in rows64(m) if r]))


def wait_for(m, text, max_frames=900, step=10):
    for _ in range(max_frames // step):
        if any(text in r for r in rows(m)):
            return
        m.frames(step)
    raise AssertionError("%r not on the screen: %s" % (text, [r for r in rows(m) if r]))


# the fields of the popup, from Name (0) to Charset (8)
F_NAME, F_HOST, F_PORT, F_TYPE, F_COLS, F_ECHO, F_ENTER, F_PROTO, F_CHARSET = range(9)


def popup(m, host="127.0.0.1", port=tc.BBS_PORT, name=None, choices=None, entry=False):
    """N (or ENTER on the chosen entry, entry=True): the popup filled in; choices =
    {field: presses of FCTN-D}; the cursor left on the last field touched"""
    m.type("\r" if entry else "N")
    wait_for(m, "CONNECTION")
    at = F_NAME
    def go(f):
        nonlocal at
        while at < f:
            m.press("FCTN", "X")
            at += 1
        while at > f:
            m.press("FCTN", "E")
            at -= 1
    for f, text in ((F_NAME, name), (F_HOST, host), (F_PORT, port)):
        if text is not None:
            go(f)
            if entry:
                for _ in range(32):
                    m.press("FCTN", "S")
            m.type(str(text))
    for f, n in sorted((choices or {}).items()):
        go(f)
        for _ in range(n):
            m.press("FCTN", "D")


def call(m, **kw):
    """the popup, then ENTER ENTER: CONNECT"""
    popup(m, **kw)
    m.type("\r\r")


def hang_up(m, wait=None):
    m.press("FCTN", "9")
    (wait or wait_for)(m, "H=HANG UP")
    m.type("H")
    wait_for(m, "BBS LIST")


def option(m, keys):
    """O, the keys, FCTN-9 back to the list"""
    m.type("O")
    wait_for(m, "OPTIONS")
    m.type(keys)
    m.press("FCTN", "9")
    wait_for(m, "BBS LIST")


def pet_char(b):
    """a PETSCII screen code (upper-case set) as ASCII: capitals, digits, signs"""
    b &= 0x7F
    if b == 0:
        return "@"
    if 1 <= b <= 26:
        return chr(64 + b)
    if 32 <= b < 64:
        return chr(b)
    if 65 <= b <= 90:
        return chr(b + 32)
    return "~"


def pet_rows(m, n=25):
    v = m.vram(0, 40 * n)
    return ["".join(pet_char(x) for x in v[r * 40:r * 40 + 40]).rstrip() for r in range(n)]


def wait_pet(m, text, n=25, max_frames=900, step=10):
    for _ in range(max_frames // step):
        if any(text in r for r in pet_rows(m, n)):
            return
        m.frames(step)
    raise AssertionError("%r not on the PETSCII screen: %s" % (text, [r for r in pet_rows(m, n) if r]))


def vd_rows(m, n=24):
    """the Viewdata screen: characters as they are, mosaics #, blank mosaics and
    the codes below 32 a space"""
    v = m.vram(0, 40 * n)
    def ch(x):
        if x in (0x80, 0xC0) or x < 32:
            return " "
        return chr(x) if x < 127 else "#"
    return ["".join(ch(x) for x in v[r * 40:r * 40 + 40]).rstrip() for r in range(n)]


def wait_vd(m, text, n=24, max_frames=900, step=10):
    for _ in range(max_frames // step):
        if any(text in r for r in vd_rows(m, n)):
            return
        m.frames(step)
    raise AssertionError("%r not on the Viewdata screen: %s" % (text, [r for r in vd_rows(m, n) if r]))


def rows27(m, n=27, pet=False):
    """40 x 27 / 40 x 25 COL in bitmap mode: each 6 x 7 cell (from pixel 8, line 0) matched
    against the font at FONT64 (>A000); ANSI: as text (inverse: the same letter),
    PETSCII: screen codes through pet_char; ? for what is not in the font"""
    base = 0x2000 if m.vregs()[4] & 4 else 0                   # 40x25 COL: >2000
    bm = m.vram(base, 0x1800)
    font = m.ram(0xA000, 2048)
    def cell(code_or_bytes):
        return tuple(b & 0xFC for b in code_or_bytes[:7])
    glyphs = {}
    for code in list(range(32, 127)) + list(range(0, 32)) + list(range(127, 256)):
        glyphs.setdefault(cell(font[code * 8:code * 8 + 8]), code)
    out = []
    for r in range(n):
        line = ""
        for c in range(40):
            x = 8 + 6 * c
            bits = []
            for i in range(7):
                y = 7 * r + i
                a = (y >> 3) * 256 + (x >> 3) * 8 + (y & 7)
                w = (bm[a] << 8) | (bm[a + 8] if a + 8 < len(bm) else 0)
                bits.append(((w << (x & 7)) >> 8) & 0xFC)
            g = tuple(bits)
            code = glyphs.get(g)
            if code is None:
                code = glyphs.get(tuple(b ^ 0xFC for b in g))
                if code is not None and pet:
                    code |= 0x80
            if code is None:
                line += "?"
            elif pet:
                line += pet_char(code)
            else:
                line += chr(code) if 32 <= code < 127 else "\u00b7"
        out.append(line.rstrip())
    return out


def wait27(m, text, n=27, pet=False, max_frames=1800, step=20):
    for _ in range(max_frames // step):
        if any(text in r for r in rows27(m, n, pet)):
            return
        m.frames(step)
    raise AssertionError("%r not on the 40x27 screen: %s" % (text, [r for r in rows27(m, n, pet) if r]))


def put_list(rig, lines):
    """a DIS/VAR 80 file APENET with these lines on DSK1 (xdm99)"""
    xdm = os.path.join(os.environ.get("XDT99", ""), "xdm99.py")
    src = os.path.join(rig.dir, "apenet.txt")
    with open(src, "w") as f:
        f.write("\n".join(lines) + "\n")
    subprocess.check_call([sys.executable, xdm, os.path.join(rig.sd, "DISKS", "_APEDSK1.DSK"),
                           "-a", src, "-n", "APENET", "-f", "DIS/VAR80"])


def ti_text(rig, name):
    """the records of a DIS/VAR file on DSK1 (xdm99), as a list of strings"""
    xdm = os.path.join(os.environ.get("XDT99", ""), "xdm99.py")
    out = os.path.join(rig.dir, name.lower() + ".txt")
    subprocess.check_call([sys.executable, xdm, os.path.join(rig.sd, "DISKS", "_APEDSK1.DSK"),
                           "-e", name, "-o", out])
    with open(out, "rb") as f:
        return f.read().decode("latin-1").split("\n")[:-1]


def disk1(rig):
    with open(os.path.join(rig.sd, "DISKS", "_APEDSK1.DSK"), "rb") as f:
        return f.read()




@unittest.skipUnless(tc.AVAILABLE, "ti99-headless with external cards not found (TI99HEADLESS)")
class TestRom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.check_call([os.path.join(REPO, "harness", "cosim", "build.sh"), tc.SERVER])
        subprocess.check_call([os.path.join(HERE, "build.sh")])

    def setUp(self):
        self.rig = tc.Rig()

    def tearDown(self):
        self.rig.close()

    def machine(self, card=None, vdp="TMS9918A"):
        m = power_on(ROM, disk="NONE", cards=[card or self.rig.card()], vdp=vdp)
        m.menu(2)
        wait_for(m, "BBS LIST", 300)
        return m

    def connect(self, m, **kw):
        call(m, **kw)
        wait_for(m, "READY")

    def test_list_screen(self):
        with self.machine() as m:
            r = rows(m)
            self.assertEqual(r[0], " APEDSK TERMINAL 1.2")
            self.assertEqual(r[2], " BBS LIST")
            self.assertIn("Empty: N for a new BBS", r[3])                # nothing read from disk
            self.assertEqual(r[21], " FCTN-E/X CHOOSE  ENTER OPEN  N NEW")
            self.assertEqual(r[22], " L LOAD  S SAVE  O OPTIONS  G HTTP")
            self.assertEqual(r[23], " FCTN+= QUIT")
            def rows_of(code):                                         # the rows a pattern uses
                p = m.vram(0x800 + code * 8, 8)
                return [y for y in range(8) if p[y]]
            for c in "HAx1.":                                          # one baseline: row 6
                self.assertEqual(max(rows_of(ord(c))), 6, c)
            self.assertEqual(max(rows_of(ord("g"))), 7)                # a descender below it
            for code in (142, 144, 153, 165):                          # accented capitals
                self.assertEqual(max(rows_of(code)), 6, code)
            self.assertEqual(m.vregs()[1] & 0x18, 0x10)                 # text mode
            m.type("XYZ")                                              # nothing for other keys
            self.assertIn("Empty", rows(m)[3])
            self.assertEqual(m.vregs()[1] & 0x18, 0x10)                # still text mode after KSCAN

    def test_popup(self):
        """the fields, the choices, the buttons; FCTN-9 closes it"""
        with self.machine() as m:
            m.type("N")
            wait_for(m, "CONNECTION")
            r = rows(m)
            self.assertIn(">Name ..... ", r[5])
            self.assertIn("Type ..... < ANSI >", r[8])
            self.assertIn("Screen ... < 40x24 >", r[9])
            self.assertIn("Echo ..... < AUTO >", r[10])
            self.assertIn("Enter .... < CR >", r[11])
            self.assertIn("Protocol . < TELNET >", r[12])
            self.assertIn("Charset .. < UK >", r[13])
            self.assertIn("SAVE", r[16])
            self.assertNotIn("ERASE", r[16])                           # a new entry
            m.type("Ab|c")                                             # no |
            self.assertIn("Name ..... Abc", rows(m)[5])
            m.press("FCTN", "S")
            self.assertIn("Name ..... Ab", rows(m)[5])
            m.press("FCTN", "X")
            m.type("a b:c")                                            # the host: no space, no :
            self.assertIn(">Host ..... abc", rows(m)[6])
            m.press("FCTN", "X")
            m.type("2x3")                                              # the port: digits
            self.assertIn("Port ..... 23", rows(m)[7])
            m.press("FCTN", "X")
            m.press("FCTN", "S")                                       # ANSI <- : VIEWDATA
            self.assertIn("< VIEWDATA >", rows(m)[8])
            m.press("FCTN", "D")
            self.assertIn("< ANSI >", rows(m)[8])
            m.press("FCTN", "X")
            m.press("FCTN", "D")
            self.assertIn("< 64x24 >", rows(m)[9])
            m.press("FCTN", "D")                                       # no 80 without the F18A
            self.assertIn("< 40x27 BW >", rows(m)[9])
            m.press("FCTN", "D")
            self.assertIn("< 40x25 COL >", rows(m)[9])
            m.press("FCTN", "D")
            self.assertIn("< 40x24 >", rows(m)[9])
            m.press("FCTN", "D")
            m.press("FCTN", "E")
            m.press("FCTN", "D")                                       # PETSCII: 40x24, RAW, echo NO
            r = rows(m)
            self.assertIn("< PETSCII >", r[8])
            self.assertIn("< 40x24 >", r[9])
            self.assertIn("< NO >", r[10])
            self.assertIn("< RAW >", r[12])
            m.press("FCTN", "X")
            m.press("FCTN", "D")                                       # PETSCII: 40x27, no 64
            self.assertIn("< 40x27 BW >", rows(m)[9])
            m.press("FCTN", "D")
            self.assertIn("< 40x25 COL >", rows(m)[9])
            m.press("FCTN", "D")
            self.assertIn("< 40x24 >", rows(m)[9])
            m.press("FCTN", "S")
            m.press("FCTN", "E")
            m.press("FCTN", "D")                                       # Viewdata: 40x24, fixed
            r = rows(m)
            self.assertIn("< VIEWDATA >", r[8])
            self.assertIn("< 40x24 >", r[9])
            m.press("FCTN", "X")
            m.press("FCTN", "D")
            self.assertIn("< 40x24 >", rows(m)[9])
            for _ in range(8):                                         # down to the buttons
                m.press("FCTN", "X")
            self.assertEqual(rows(m)[13][1], " ")                      # no field chosen
            line = m.vram(16 * 40, 40)
            inv = inverse.inverse_map()
            self.assertEqual(line[2:11], bytes(inv[ord(c) - 32] for c in " CONNECT "))
            m.press("FCTN", "D")                                       # SAVE in inverse
            line = m.vram(16 * 40, 40)
            self.assertEqual(line[3:10], b"CONNECT")
            self.assertEqual(line[13:19], bytes(inv[ord(c) - 32] for c in " SAVE "))
            m.press("FCTN", "D")                                       # no ERASE: BACK
            self.assertEqual(m.vram(16 * 40 + 28, 6), bytes(inv[ord(c) - 32] for c in " BACK "))
            m.press("FCTN", "9")                                       # FCTN-9: nothing kept
            wait_for(m, "Empty")
            self.assertNotIn("CONNECTION", "\n".join(rows(m)))
            m.type("N")                                                # empty again
            wait_for(m, "CONNECTION")
            self.assertEqual(rows(m)[5].rstrip("· "), "·>Name .....")
            m.type("C")                                                # a letter of a field: text
            self.assertIn("Name ..... C", rows(m)[5])
            m.type("\r")                                               # ENTER: on CONNECT
            m.type("S")                                                # S: SAVE, but no host
            wait_for(m, "Type the host first.")
            m.press("FCTN", "9")
            wait_for(m, "Empty")

    def test_session(self):
        with self.machine() as m:
            self.connect(m)
            r = rows(m)
            self.assertEqual(r[0], "FAKE BBS")                        # ESC[2J ESC[H: cleared, at home
            self.assertEqual(r[1], "NEGO DO-1 DO-3 WILL-24 WILL-31")
            self.assertEqual(r[2], "TTYPE ANSI")
            self.assertEqual(r[3], "NAWS 40x23")
            self.assertEqual(m.vram(4 * 40, 4), bytes([0xC9, 0xCD, 0xCD, 0xBB]))   # CP437 as is
            self.assertEqual(m.vram(5 * 40, 6), b"IAC>\xff<")            # IAC IAC -> >FF
            self.assertIn(HOST, r[23])
            self.assertIn("ANSI 40x23", r[23])
            self.assertIn("F9 MENU", r[23])
            m.type("Hello\r")
            wait_for(m, "Hello")
            self.assertNotIn("HelloHello", "\n".join(rows(m)))         # the BBS echoes, we do not

            # the ANSI test page
            m.type("ANSI\r")
            wait_for(m, "ANSI DONE")
            r = rows(m)
            self.assertEqual(r[0], "ANSI TEST")
            self.assertEqual(r[4][9:11], "XX")
            self.assertEqual(r[9], "LINEA")                            # ESC[K from column 6
            self.assertEqual(r[2][29:34], "ROSSO")                     # SGR read and ignored
            self.assertEqual(r[13][:11], "CPR ^[12;3R")                # ESC[6n answered
            self.assertEqual(r[19][19], "Z")
            self.assertEqual(r[13][11], "U")                           # ESC[s ... ESC[u
            self.assertEqual(m.vram(15 * 40, 5), bytes([0xC9, 0xCD, 0xCD, 0xCD, 0xBB]))

            # what the keys send
            m.type("KEYS\r")
            wait_for(m, "KEYS: Q")
            m.press("CTRL", "C")
            m.press("FCTN", "E")
            m.press("FCTN", "7")
            m.press("FCTN", "S")
            m.press("FCTN", "1")
            m.press("ENTER")
            m.type("Q")
            wait_for(m, "KEYS DONE")
            text = "\n".join(rows(m))
            self.assertIn("03 1B 5B 41 1B 08 7F 0D", text)

            # FCTN-9, H: hang up, back to the list
            hang_up(m)

    def test_local_echo(self):
        """AUTO: local echo while the server does not echo (WONT ECHO), off again after WILL ECHO"""
        with self.machine() as m:
            self.connect(m)
            m.type("NOECHO\r")
            wait_for(m, "NOECHO ON")
            m.type("AB\r")
            wait_for(m, "GOT 41 42 0D")
            self.assertIn("AB", rows(m))                               # our own echo
            m.type("ECHO\r")
            tc.wait_line(m, "ECHO ON")
            m.type("CD\r")
            tc.wait_line(m, "CD")
            self.assertNotIn("CDCD", "\n".join(rows(m)))

    def test_plain_service(self):
        """a service that is not a BBS (no telnet, no echo): RAW, ENTER = CR LF, echo NO"""
        with self.machine() as m:
            call(m, port=tc.RAW_PORT, choices={F_ENTER: 1, F_PROTO: 1})
            wait_for(m, "RAW READY")
            m.type("HI\r")
            wait_for(m, "GOT 48 49 0D 0A")
            self.assertIn("HI", rows(m))                               # AUTO: local echo
            hang_up(m)
            call(m, port=tc.RAW_PORT, choices={F_ECHO: 2, F_ENTER: 1, F_PROTO: 1})
            wait_for(m, "RAW READY")
            m.type("XY\r")
            wait_for(m, "GOT 58 59 0D 0A")
            self.assertNotIn("XY", rows(m))
            hang_up(m)
        self.assertNotIn(b"APENET", disk1(self.rig))                  # nothing written unasked

    def test_64_columns(self):
        """bitmap mode, 64 x 23 for the BBS, the same ANSI handling; back to text mode after"""
        with self.machine() as m:
            call(m, choices={F_COLS: 1})
            wait64(m, "READY")
            v = m.vregs()
            self.assertEqual((v[0] & 2, v[1] & 0x18, v[3], v[4]), (2, 0, 0x9F, 0x03))   # bitmap
            r = rows64(m)
            self.assertEqual(r[0], "FAKE BBS")
            self.assertEqual(r[3], "NAWS 64x23")
            self.assertIn("ANSI 64x23", r[23])
            self.assertIn("F9 MENU", r[23])
            self.assertEqual(r[4][:4], "·" * 4)                   # CP437 box corner, lines
            m.type("Hello\r")
            wait64(m, "Hello")
            m.type("ANSI\r")
            wait64(m, "ANSI DONE")
            r = rows64(m)
            self.assertEqual(r[0], "ANSI TEST")
            self.assertEqual(r[4][9:11], "XX")
            self.assertEqual(r[9], "LINEA")
            self.assertEqual(r[13][:11], "CPR ^[12;3R")
            self.assertEqual(r[19][19], "Z")
            self.assertEqual(r[13][11], "U")
            m.type("COLORS\r")                                         # inverse: the cell XOR
            wait64(m, "COLORS DONE")
            r = rows64(m)
            i = next(n for n, t in enumerate(r) if t == "COLORS")
            self.assertEqual(inverse64(m, i + 1)[:8], ".Hi.A1..")    # the space is a full block
            self.assertEqual(r[i + 1][0], "a")
            self.assertEqual(r[i + 1][7], "b")
            m.type("BIG\r")                                            # scrolling
            wait64(m, "END", 6000)
            self.assertIn("ANSI 64x23", rows64(m)[23])
            hang_up(m, wait64)
            self.assertEqual(m.vregs()[1] & 0x18, 0x10)                 # text mode again

    def test_bulk(self):
        with self.machine() as m:
            self.connect(m)
            m.type("BIG\r")
            wait_for(m, "END", 3000)
            self.assertIn("ANSI 40x23", rows(m)[23])                   # the status row survived

    def test_bbs_hangs_up(self):
        with self.machine() as m:
            self.connect(m)
            m.type("QUIT\r")
            wait_for(m, "Closed by the BBS")
            m.type(" ")
            wait_for(m, "BBS LIST")

    def test_connection_refused(self):
        """the popup stays, with the message"""
        with self.machine() as m:
            call(m, port=1)
            wait_for(m, "Connection failed.")
            self.assertIn("CONNECTION", rows(m)[4])
            m.type("B")                                                # B: BACK
            wait_for(m, "Empty")

    def save_file(self, m, name=None):
        """S in the list, the name (DSK1.APENET if None), ENTER"""
        m.type("S")
        wait_for(m, "SAVE: DSK1.")
        if name:
            for _ in range(20):
                m.press("FCTN", "S")
            m.type(name)
        m.type("\r")
        wait_for(m, "Saved.")

    def load_file(self, m):
        m.type("L")
        wait_for(m, "LOAD: DSK1.APENET")
        m.type("\r")
        wait_for(m, "Loaded.")

    def test_list(self):
        """SAVE in the popup puts the entry in the list (memory); S and L write and read
        the file; ERASE; the file is not read at the start"""
        with self.machine() as m:
            popup(m, name="Finta", choices={F_ENTER: 1})
            m.type("\r")                                               # ENTER: the buttons
            m.press("FCTN", "D")
            m.type("\r")                                               # SAVE
            wait_for(m, "In the list. S saves")
            r = rows(m)
            self.assertEqual(r[3][:8], " >Finta ")
            self.assertIn(HOST, r[3])
            self.assertEqual(r[18][34:], "1/1")
            self.assertNotIn(b"APENET", disk1(self.rig))
            m.type("S")                                                # FCTN-9: nothing written
            wait_for(m, "SAVE: DSK1.APENET")
            m.press("FCTN", "9")
            m.frames(60)
            self.assertNotIn(b"APENET", disk1(self.rig))
            self.save_file(m)
        img = disk1(self.rig)
        self.assertIn(b"Finta|" + HOST.encode() + b"|TA C40 E0 N1 P0 S0", img)
        with self.machine() as m:                                       # not read at start
            self.assertIn("Empty", rows(m)[3])
            self.load_file(m)
            self.assertEqual(rows(m)[3][:8], " >Finta ")
            popup(m, entry=True)                                        # ENTER: the entry
            r = rows(m)
            self.assertIn("Name ..... Finta", r[5])
            self.assertIn("Port ..... %d" % tc.BBS_PORT, r[7])
            self.assertIn("< CR LF >", r[11])
            self.assertIn("ERASE", r[16])
            m.type("\r\r")                                             # CONNECT
            wait_for(m, "READY")
            hang_up(m)
            self.assertEqual(rows(m)[3][:8], " >Finta ")               # still chosen
            popup(m, entry=True, name="Other")                         # changed, SAVE: replaced
            m.type("\rS")
            wait_for(m, "In the list.")
            self.assertEqual(rows(m)[3][:8], " >Other ")
            self.assertEqual(rows(m)[4], "")
            m.type("\r")
            wait_for(m, "CONNECTION")
            m.type("\r")
            m.type("E")                                                # ERASE
            wait_for(m, "Erased.")
            self.assertIn("Empty", rows(m)[3])
        with self.machine() as m:                                       # not saved: still there
            self.load_file(m)
            self.assertEqual(rows(m)[3][:8], " >Finta ")
            m.type("L")                                                # another file: an error
            wait_for(m, "LOAD: DSK1.APENET")
            m.press("FCTN", "S")
            m.press("FCTN", "S")
            m.type("X\r")
            wait_for(m, "Disk error.")
            self.assertEqual(rows(m)[3][:8], " >Finta ")               # nothing lost
            m.type("L")
            wait_for(m, "LOAD: DSK1.APENX")                           # the last name typed
            m.press("FCTN", "9")

    def test_scroll(self):
        """a file of 1.0 (options line, name|host:port) and of 1.1 with settings; 50
        entries at most, 15 on the screen, the list scrolls"""
        lines = ["#P1S1E0N0C0A1", "Old one|old.example.org:2323", "No port|noport.example.org"]
        lines += ["BBS %02d|bbs%02d.example.net:23|TP C80 E2 N1 P1 S1" % (i, i) for i in range(3, 55)]
        put_list(self.rig, lines)
        with self.machine() as m:
            self.load_file(m)
            r = rows(m)
            self.assertEqual(r[3][:9], " >Old one")
            self.assertIn("old.example.org:2323", r[3])
            self.assertEqual(r[4][:9], "  No port")
            self.assertEqual(r[4][18:].rstrip(), "noport.example.org")
            self.assertEqual(r[17][:9], "  BBS 15 ")
            self.assertEqual(r[18][34:], "1/50")                       # 50 kept
            self.assertEqual(m.vregs()[7], 0xF4)                       # the old options: ignored
            for _ in range(16):
                m.press("FCTN", "X")
            r = rows(m)
            self.assertEqual(r[17][:9], " >BBS 17 ")                   # the 17th entry, at the bottom
            self.assertEqual(r[3][:9], "  BBS 03 ")
            self.assertEqual(r[18][34:], "17/50")
            for _ in range(35):
                m.press("FCTN", "X")
            self.assertEqual(rows(m)[17][:9], " >BBS 50 ")             # the last one: it stops
            self.assertEqual(rows(m)[18][34:], "50/50")
            for _ in range(15):
                m.press("FCTN", "E")
            self.assertEqual(rows(m)[3][:9], " >BBS 35 ")              # up: it scrolls back
            popup(m, entry=True, host=None, port=None)                 # the settings read
            r = rows(m)
            self.assertIn("Host ..... bbs35.example.net", r[6])
            self.assertIn("< PETSCII >", r[8])
            self.assertIn("< 40x24 >", r[9])                           # PETSCII: no 80
            self.assertIn("< NO >", r[10])
            self.assertIn("< CR LF >", r[11])
            self.assertIn("< RAW >", r[12])
            self.assertIn("< IT >", r[13])
            m.press("FCTN", "9")
            m.type("N")                                                # 25: full
            wait_for(m, "CONNECTION")
            m.press("FCTN", "X")
            m.type("x.org\rS")
            wait_for(m, "The list is full (25 BBS).")

    def test_options(self):
        """the options of taste last for the session, they are not saved"""
        with self.machine() as m:
            m.type("O")
            wait_for(m, "OPTIONS")
            r = rows(m)
            self.assertIn("WHITE ON BLUE", r[3])
            self.assertIn("YES", r[4])
            self.assertIn("YES", r[5])
            self.assertIn("No F18A", r[10])
            self.assertIn("1-3 CHANGE  F9 BACK", r[22])
            m.type("1")
            self.assertIn("GREEN ON BLACK", rows(m)[3])
            self.assertEqual(m.vregs()[7], 0x31)
            m.type("2")
            self.assertIn("NO", rows(m)[4])
            m.press("FCTN", "=")                                       # no QUIT here
            m.frames(30)
            self.assertIn("OPTIONS", rows(m)[0])
            m.press("FCTN", "9")
            wait_for(m, "BBS LIST")
            self.connect(m)
            self.assertEqual(rows(m)[3], "NAWS 40x24")
            self.assertNotIn("F9 MENU", rows(m)[23])
            hang_up(m)
            self.save_file(m)
        self.assertNotIn(b"#P", disk1(self.rig))
        with self.machine() as m:                                       # not saved: defaults
            self.assertEqual(m.vregs()[7], 0xF4)

    def test_inverse_40(self):
        """SGR 7 in 40 columns: the inverse characters of inverse.py"""
        with self.machine() as m:
            self.connect(m)
            m.type("COLORS\r")
            wait_for(m, "COLORS DONE")
            r = rows(m)
            i = r.index("COLORS")
            line = m.vram((i + 1) * 40, 8)
            inv = inverse.inverse_map()
            self.assertEqual(line, b"a" + bytes(inv[ord(c) - 32] for c in "Hi A1.") + b"b")
            self.assertEqual(inv[ord("i") - 32], inv[ord("I") - 32])     # lower case: the capital
            for c in "H1. ":
                code = inv[ord(c) - 32]
                self.assertEqual(m.vram(0x800 + code * 8, 8),
                                 bytes(255 - b for b in m.vram(0x800 + ord(c) * 8, 8)))
            self.assertEqual(m.vram((i + 2) * 40, 3), b"RGN")             # colours: ignored

    def test_80_columns(self):
        """F18A: 80 x 25, a colour byte per position, ANSI colours and inverse"""
        with self.machine(vdp="F18A") as m:
            m.type("O")
            wait_for(m, "OPTIONS")
            self.assertIn("F18A: 80 columns", rows(m)[10])
            m.press("FCTN", "9")
            wait_for(m, "BBS LIST")
            call(m, choices={F_COLS: 2})
            wait80(m, "READY")
            v = m.vregs()
            self.assertEqual((v[0] & 4, v[1] & 0x18), (4, 0x10))       # 80-column text mode
            r = rows80(m)
            self.assertEqual(r[0], "FAKE BBS")
            self.assertEqual(r[3], "NAWS 80x25")
            self.assertIn("ANSI 80x25", r[25])
            self.assertIn("F9 MENU", r[25])
            self.assertEqual(attr80(m, 0, 0), 0xB0)                    # bold yellow (SGR 1;33)
            self.assertEqual(attr80(m, 3, 0), 0x70)                    # light grey on black
            m.type("COLORS\r")
            wait80(m, "COLORS DONE")
            r = rows80(m)
            i = r.index("COLORS")
            self.assertEqual(r[i + 1][:8], "aHi A1.b")
            self.assertEqual([attr80(m, i + 1, c) for c in (0, 1, 7)], [0x70, 0x07, 0x70])
            self.assertEqual([attr80(m, i + 2, c) for c in range(3)], [0x10, 0xA0, 0x70])
            self.assertEqual([attr80(m, i + 3, c) for c in range(2)], [0x34, 0x43])
            m.type("ANSI\r")
            wait80(m, "ANSI DONE")
            r = rows80(m)
            self.assertEqual(r[4][9:11], "XX")
            self.assertEqual(r[13][:11], "CPR ^[12;3R")
            m.type("BIG\r")
            wait80(m, "END", 6000)
            self.assertIn("ANSI 80x25", rows80(m)[25])
            hang_up(m, wait80)
            v = m.vregs()
            self.assertEqual((v[0] & 4, v[1] & 0x18), (0, 0x10))       # 40 columns again
            option(m, "3")                                             # two colours
            call(m, choices={F_COLS: 2})
            wait80(m, "READY")
            self.assertEqual(attr80(m, 0, 0), 0xF4)                    # the palette, no colour
            m.type("COLORS\r")
            wait80(m, "COLORS DONE")
            i = rows80(m).index("COLORS")
            self.assertEqual([attr80(m, i + 1, c) for c in (0, 1)], [0xF4, 0x4F])

    def xfer(self, m, cmd, key, name, wait="Done.", proto="X"):
        """the BBS command, then F9 D / U and the file name (U: the protocol)"""
        m.type(cmd + "\r")
        tc.wait_line(m, cmd)
        m.press("FCTN", "9")
        wait_for(m, "D=DOWNLOAD")
        m.type(key)
        wait_for(m, "DSK1.")
        for _ in range(16):
            m.press("FCTN", "S")
        m.type(name + "\r")
        if key == "U":
            wait_for(m, "X=XMODEM K=XMODEM-1K Y=YMODEM")
            m.type(proto)
        wait_for(m, wait, 6000)
        m.type(" ")

    def test_xmodem(self):
        """download TIFILES (128 and 1K blocks) and a plain file, upload them back"""
        prog = fake_bbs.test_program()
        recv = os.path.join(self.rig.dir, "xrecv.bin")
        with self.machine() as m:
            self.connect(m)
            self.xfer(m, "XSEND", "D", "DSK1.TEST")
            wait_for(m, "XSEND OK")
            self.xfer(m, "XRECV", "U", "DSK1.TEST")
            wait_for(m, "XRECV OK 896")
            with open(recv, "rb") as f:
                self.assertEqual(f.read(), prog)                        # the same file back
            # again, 1K blocks: the file is there, replace it
            m.type("XSEND1K\r")
            tc.wait_line(m, "XSEND1K")
            m.press("FCTN", "9")
            wait_for(m, "D=DOWNLOAD")
            m.type("D")
            wait_for(m, "DSK1.TEST")
            m.type("\r")
            wait_for(m, "Replace it? Y/N")
            m.type("Y")
            wait_for(m, "Done.", 6000)
            m.type(" ")
            wait_for(m, "XSEND OK")
            os.remove(recv)
            self.xfer(m, "XRECV", "U", "DSK1.TEST")
            wait_for(m, "XRECV OK 896")
            with open(recv, "rb") as f:
                self.assertEqual(f.read(), prog)
            # a file that is not a TI file: DIS/FIX 128
            self.xfer(m, "XSENDTXT", "D", "DSK1.TEXT")
            wait_for(m, "XSEND OK")
            self.xfer(m, "XRECV", "U", "DSK1.TEXT")
            wait_for(m, "XRECV OK 640")
            with open(recv, "rb") as f:
                got = f.read()
            self.assertEqual(got[:16], bytes([7]) + b"TIFILES" + bytes([0, 2, 0, 2, 0, 128, 3, 0]))
            self.assertEqual(got[128:128 + 384], fake_bbs.TEXT_FILE.ljust(384, b"\x1a"))
            # a name that is not DSKn.NAME, a file that is not there
            m.press("FCTN", "9")
            wait_for(m, "D=DOWNLOAD")
            m.type("U")
            wait_for(m, "DSK1.")
            for _ in range(16):
                m.press("FCTN", "S")
            m.type("DSK1.NONE\r")
            wait_for(m, "File not found.")
            m.type(" ")
            m.press("FCTN", "9")
            wait_for(m, "D=DOWNLOAD")
            m.type("U")
            wait_for(m, "DSK1.")
            for _ in range(16):
                m.press("FCTN", "S")
            m.type("FOO\r")
            wait_for(m, "DSKn.NAME")
            m.type(" ")
            m.type("QUIT\r")
            wait_for(m, "Closed by the BBS")

    def test_ymodem(self):
        """YMODEM download (block 0 known, blocks of 1024), upload back as YMODEM
        and as XMODEM-1K (a block of 1024 where 4 sectors are left)"""
        prog = fake_bbs.test_program_big()
        with self.machine() as m:
            self.connect(m)
            self.xfer(m, "YSEND", "D", "DSK1.YTEST")
            wait_for(m, "YSEND OK")
            self.xfer(m, "YRECV", "U", "DSK1.YTEST", proto="Y")
            wait_for(m, "YRECV OK YTEST 1664")
            with open(os.path.join(self.rig.dir, "yrecv.bin"), "rb") as f:
                self.assertEqual(f.read(), prog)                        # the same file back
            self.xfer(m, "XRECV", "U", "DSK1.YTEST", proto="K")
            wait_for(m, "XRECV OK 1664")
            with open(os.path.join(self.rig.dir, "xrecv.bin"), "rb") as f:
                self.assertEqual(f.read(), prog)

    def test_http(self):
        """G in the list: HTTP downloads from a server on the PC; a TIFILES file
        keeps its type, a plain file is DIS/FIX 128; a .DSK image is not saved;
        an answer that is not 200 and https shown"""
        web = os.path.join(self.rig.dir, "web")
        os.makedirs(web)
        big = fake_bbs.test_program_big()
        with open(os.path.join(web, "big.tfi"), "wb") as f:
            f.write(big)
        with open(os.path.join(web, "hello.txt"), "wb") as f:
            f.write(fake_bbs.TEXT_FILE)
        image = os.path.join(REPO, "SD", "DISKS", "NETTEST.DSK")
        with open(image, "rb") as f, open(os.path.join(web, "nettest.dsk"), "wb") as g:
            g.write(f.read())
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=web)
        handler.log_message = lambda *a: None
        server = http.server.HTTPServer(("127.0.0.1", 2380), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        xdm = os.path.join(os.environ.get("XDT99", ""), "xdm99.py")

        def get(m, url, name=None, done="Done."):
            for _ in range(80):
                m.press("FCTN", "S")
            m.type(url + "\r")
            if name:
                wait_for(m, "SAVE TO:")
                for _ in range(16):
                    m.press("FCTN", "S")
                m.type(name + "\r")
            wait_for(m, done, 3000)
            m.type(" ")
            wait_for(m, "URL (http://")
        try:
            with self.machine() as m:
                self.assertIn("G HTTP", rows(m)[22])
                m.type("G")
                wait_for(m, "URL (http://")
                get(m, "127.0.0.1:2380/big.tfi", "DSK1.BIG")
                out = os.path.join(self.rig.dir, "big.out")
                subprocess.check_call([sys.executable, xdm, os.path.join(self.rig.sd, "DISKS", "_APEDSK1.DSK"),
                                       "-e", "BIG", "-o", out])
                with open(out, "rb") as f:
                    self.assertEqual(f.read(), big[128:128 + 1500])      # PROGRAM, its 1500 bytes
                get(m, "http://127.0.0.1:2380/hello.txt", "DSK1.HELLO")
                cat = subprocess.run([sys.executable, xdm, os.path.join(self.rig.sd, "DISKS", "_APEDSK1.DSK")],
                                     capture_output=True, text=True).stdout
                self.assertRegex(cat, r"HELLO\s+\d+\s+DIS/FIX 128")
                dsk2 = os.path.join(self.rig.sd, "DISKS", "_APEDSK2.DSK")
                with open(dsk2, "rb") as g:
                    before = g.read()
                get(m, "127.0.0.1:2380/nettest.dsk", "DSK2.X", done="A disk image: not saved.")
                with open(dsk2, "rb") as g:
                    self.assertEqual(g.read(), before)                   # DSK2 untouched, no file
                get(m, "127.0.0.1:2380/none", "DSK1.NONE", done="404")
                get(m, "https://example.org/x", done="https: not possible")
                m.press("FCTN", "9")
                wait_for(m, "BBS LIST")
        finally:
            server.shutdown()
            server.server_close()

    def test_xmodem_raw(self):
        """XMODEM over raw TCP: >FF is not doubled (the test file has every byte value)"""
        prog = fake_bbs.test_program()
        recv = os.path.join(self.rig.dir, "xrecv.bin")
        with self.machine() as m:
            call(m, port=tc.RAW_PORT, choices={F_PROTO: 1})
            wait_for(m, "RAW READY")
            self.xfer(m, "XSEND", "D", "DSK1.RAW")
            wait_for(m, "XSEND OK")
            self.xfer(m, "XRECV", "U", "DSK1.RAW")
            wait_for(m, "XRECV OK 896")
            with open(recv, "rb") as f:
                self.assertEqual(f.read(), prog)

    def test_quit(self):
        """no way out during a session (FCTN-=, no Q in the menu); FCTN-= in the list,
        after 80 columns with colours on the F18A: the title screen as at power-up"""
        with power_on(ROM, disk="NONE", cards=[self.rig.card()], vdp="F18A") as m:
            m.frames(120)
            title = m.screenshot()
            for typ in (0, 1):                                         # ANSI 80, PETSCII
                m.menu(2)
                wait_for(m, "BBS LIST", 300)
                if typ:
                    call(m, port=tc.RAW_PORT, choices={F_TYPE: 1})
                    wait_pet(m, "RAW READY")
                else:
                    call(m, choices={F_COLS: 2})
                    wait80(m, "READY")
                m.press("FCTN", "=")
                m.frames(60)
                m.press("FCTN", "9")
                menu = rows80(m)[25] if not typ else pet_rows(m, 26)[25]
                self.assertIn("H=HANG UP D=DOWNLOAD U=UPLOAD", menu)
                self.assertNotIn("Q", menu.split("UPLOAD")[1])
                m.type("Q")                                            # nothing
                m.frames(60)
                m.press("FCTN", "9")
                m.type("H")
                wait_for(m, "BBS LIST")
                m.press("FCTN", "=")
                m.frames(120)
                self.assertEqual(m.screenshot(), title)

    def print_screen(self, m, wait=wait_for, name=None):
        """F9 P: the screen to DSK1.SCREEN (or name)"""
        m.press("FCTN", "9")
        wait(m, "P=PRINT")
        m.type("P")
        wait(m, "FILE:")
        if name:
            for _ in range(12):
                m.press("FCTN", "S")
            m.type(name)
        m.type("\r")
        wait(m, "Saved.")
        m.type(" ")

    def test_print_screen(self):
        """F9 P: the BBS rows as ASCII in a DIS/VAR 80 file, the spaces at the end
        off: ANSI in text mode and in 64 columns, PETSCII in 40x27, Viewdata"""
        with self.machine() as m:
            self.connect(m)
            m.type("ANSI\r")
            wait_for(m, "ANSI DONE")
            r = rows(m)
            self.print_screen(m)
            f = ti_text(self.rig, "SCREEN")
            self.assertEqual(len(f), 23)
            self.assertEqual(f[0], "ANSI TEST")
            self.assertEqual(f[9], "LINEA")
            self.assertEqual(f[15][:5], "+---+")                       # CP437 box drawing
            self.assertEqual(f[13][:11], "CPR ^[12;3R")
            self.assertEqual(f[19][19], "Z")
            self.assertIn("F9 MENU", rows(m)[23])                      # the status row back
            hang_up(m)
            call(m, choices={F_COLS: 1})                              # 64 columns
            wait64(m, "READY")
            m.type("ANSI\r")
            wait64(m, "ANSI DONE")
            r = rows64(m)
            self.print_screen(m, wait64, "DSK1.SCR64")
            f = ti_text(self.rig, "SCR64")
            self.assertEqual(f[0], "ANSI TEST")
            self.assertEqual(f[9], "LINEA")
            self.assertEqual(f[13][:11], "CPR ^[12;3R")
            hang_up(m, wait64)
            call(m, port=tc.RAW_PORT, choices={F_TYPE: 1, F_COLS: 1})   # PETSCII 40x27
            wait27(m, "RAW READY", pet=True)
            m.type("PETSCII\r")
            wait27(m, "PETSCII DONE", pet=True)
            r = rows27(m, pet=True)
            self.print_screen(m, lambda m, t: wait27(m, t.upper(), pet=True), "DSK1.SCRPET")
            f = ti_text(self.rig, "SCRPET")
            self.assertEqual(len(f), 25)
            self.assertEqual(f[0], "PETSCII TEST")
            self.assertEqual(f[2][:4], "REVN")                         # reverse: the letters
            hang_up(m, lambda m, t: wait27(m, t, pet=True))

    def test_print_viewdata(self):
        """F9 P on a Viewdata page: attributes and mosaics made into spaces and #"""
        with self.machine() as m:
            call(m, choices={F_TYPE: 2})
            wait_vd(m, "READY")
            m.type("VIEWDATA")
            m.press("CTRL", "M")
            wait_vd(m, "VIEWDATA DONE")
            self.print_screen(m, lambda m, t: wait_vd(m, t), "DSK1.SCRVD")
            f = ti_text(self.rig, "SCRVD")
            self.assertEqual(len(f), 24)
            self.assertEqual(f[0], "VIEWDATA TEST")
            self.assertEqual(f[1], " RED")
            self.assertEqual(f[2][:5], " ##A#")                        # mosaics, a capital through
            self.assertEqual(f[4], "   BG")

    def test_petscii(self):
        """PETSCII without the F18A: 40 x 24, two colours, raw TCP; the codes of the
        C64, the two sets, the keys"""
        with self.machine() as m:
            font = m.vram(0x800, 2048)                                 # the menus' font
            call(m, port=tc.RAW_PORT, choices={F_TYPE: 1})
            wait_pet(m, "RAW READY", 24)
            self.assertEqual(m.vregs()[1] & 0x18, 0x10)                # text mode
            m.type("PETSCII\r")
            wait_pet(m, "PETSCII DONE", 24)
            r = pet_rows(m, 24)
            self.assertEqual(r[0], "PETSCII TEST")
            self.assertEqual(r[1], "RGB")                              # colours: ignored
            self.assertEqual(m.vram(80, 4), bytes([0x92, 0x85, 0x96, 0x0E]))    # REV in reverse, N
            self.assertEqual(m.vram(120, 7), bytes([112, 64, 110, 32, 94, 32, 102]))
            self.assertEqual(r[4], "ABCDFGH")                          # DEL
            self.assertEqual(r[5][:3], "XZY")                          # INST
            self.assertEqual(r[6][5], "*")                             # cursor moves
            self.assertEqual(m.vram(5 * 40 + 6, 1), bytes([30]))       # ^ = up arrow
            self.assertEqual(r[7], "PETSCII DONE")
            p = m.vram(0x800 + 64 * 8, 8)                              # 64: a horizontal line
            self.assertEqual(p, bytes([0, 0, 0, 0xFC, 0, 0, 0, 0]))
            self.assertEqual(m.vram(0x800 + (128 + 64) * 8, 8), bytes(255 - b for b in p))
            # the lower-case set: unshifted letters are a-z, shifted the capitals
            m.type("PETLOWER\r")
            wait_pet(m, "LOWER DONE", 24)
            i = next(n for n, t in enumerate(pet_rows(m, 24)) if t == "LOWER DONE")
            self.assertEqual(m.vram((i - 1) * 40, 4), bytes([1, 2, 65, 66]))
            self.assertEqual(m.vram(0x800 + 1 * 8, 8), font[ord("a") * 8:ord("a") * 8 + 8])
            # keys: letters as on the C64 (lower-case set: shifted capitals), DEL, the arrows
            m.type("ab")
            m.type("C")
            m.press("FCTN", "S")
            m.press("FCTN", "E")
            m.press("FCTN", "X")
            m.press("FCTN", "D")
            m.type("\r")
            wait_pet(m, "1D 0D", 24, 600)                              # the whole line
            got = [t for t in pet_rows(m, 24) if t.startswith("GOT")]
            self.assertEqual(got[-1], "GOT 41 42 C3 14 91 11 1D 0D")
            hang_up(m, lambda m, s: wait_pet(m, s.lower(), 24))    # (the lower-case set)

    def test_ansi_40x27(self):
        """ANSI 40x27 without the F18A: bitmap mode, cells of 6 x 7, 26 rows for the
        BBS and the status row; the ANSI page, inverse, scrolling; text mode after"""
        with self.machine() as m:
            popup(m, name="Bitmap", choices={F_COLS: 2})               # 64x24, (80), 40x27
            m.type("\rS")
            wait_for(m, "In the list.")
            self.save_file(m)
            self.assertIn(b"Bitmap|" + HOST.encode() + b"|TA C40x27 E0 N0 P0 S0", disk1(self.rig))
            self.load_file(m)                                          # read back
            m.type("\r")
            wait_for(m, "CONNECTION")
            self.assertIn("Screen ... < 40x27 BW >", rows(m)[9])
            m.type("\r\r")
            wait27(m, "READY")
            v = m.vregs()
            self.assertEqual((v[0] & 2, v[1] & 0x18), (2, 0))          # bitmap
            r = rows27(m)
            self.assertEqual(r[0], "FAKE BBS")
            self.assertEqual(r[3], "NAWS 40x26")
            self.assertIn("ANSI 40x26", r[26])
            self.assertIn("F9 MENU", r[26])
            font = m.ram(0xA000, 2048)                                 # text: 6 rows and a blank one
            self.assertEqual([font[69 * 8 + i] & 0xFC != 0 for i in range(7)], [True] * 6 + [False])
            self.assertTrue(all(font[179 * 8 + i] & 0xFC for i in range(7)))   # a line: joined
            m.type("ANSI\r")
            wait27(m, "ANSI DONE")
            r = rows27(m)
            self.assertEqual(r[0], "ANSI TEST")
            self.assertEqual(r[4][9:11], "XX")
            self.assertEqual(r[9], "LINEA")
            self.assertEqual(r[13][:11], "CPR ^[12;3R")
            self.assertEqual(r[19][19], "Z")
            self.assertEqual(r[13][11], "U")
            m.type("LINES\r")                                         # 41 lines: it scrolls
            wait27(m, "LINES DONE", max_frames=3600)
            m.frames(60)                                               # the last scroll
            r = rows27(m)
            self.assertEqual(r[24], "LINES DONE")
            self.assertEqual(r[23], "LINE 39")
            self.assertEqual(r[0], "LINE 16")
            self.assertIn("ANSI 40x26", r[26])                         # the status row stayed
            hang_up(m, wait27)
            self.assertEqual(m.vregs()[1] & 0x18, 0x10)                # text mode again

    def test_petscii_40x27(self):
        """PETSCII 40x27 without the F18A: the 25 rows of the C64 in bitmap mode, the
        status row below; DEL and INST through the shadow; scrolling"""
        with self.machine() as m:
            call(m, port=tc.RAW_PORT, choices={F_TYPE: 1, F_COLS: 1})
            wait27(m, "RAW READY", pet=True)
            r = rows27(m, pet=True)
            self.assertIn("127.0.0.1:2325 PETSCII", r[25])
            font = m.ram(0xA000, 2048)                                 # E: 6 rows, the inverse whole
            self.assertEqual([font[5 * 8 + i] & 0xFC != 0 for i in range(7)], [True] * 6 + [False])
            self.assertEqual(font[133 * 8 + 6] & 0xFC, 0xFC)
            m.type("PETSCII\r")
            wait27(m, "PETSCII DONE", pet=True)
            r = rows27(m, pet=True)
            self.assertEqual(r[0], "PETSCII TEST")
            self.assertEqual(r[2][:4], "REVN")                         # REV in reverse
            self.assertEqual(r[4], "ABCDFGH")                          # DEL
            self.assertEqual(r[5][:3], "XZY")                          # INST
            self.assertEqual(r[6][5], "*")
            m.type("PETBIG\r")
            wait27(m, "BIG DONE", pet=True, max_frames=3600)
            m.frames(30)
            r = rows27(m, pet=True)
            self.assertEqual(r[23], "BIG DONE")                        # 25 rows: 0-24
            self.assertEqual(r[22], "LINE 29")
            self.assertEqual(r[0], "LINE 07")
            self.assertIn("F9 MENU", r[25])
            hang_up(m, lambda m, s: wait27(m, s, pet=True))
            self.assertEqual(m.vregs()[1] & 0x18, 0x10)

    def test_40x25_col_scroll(self):
        """40x25 COL scrolling (the mirror in RAM, B6TOP): PETSCII's coloured
        page moves up whole rows, the pixels and the colours together"""
        def line(v, base, y):
            return bytes(v[base + (y >> 3) * 256 + b * 8 + (y & 7)] for b in range(1, 31))
        with self.machine() as m:
            call(m, port=tc.RAW_PORT, choices={F_TYPE: 1, F_COLS: 2})
            wait27(m, "RAW READY", pet=True)
            m.type("PETDEMO\r")
            wait27(m, "YOUR CHOICE", pet=True)
            m.frames(30)
            a = m.vram(0, 0x3800)
            ryc = [i for i, r in enumerate(rows27(m, pet=True)) if "YOUR CHOICE" in r][0]
            for _ in range(14):                                       # GOT 58 0D, GOT 0D...
                m.type("X\r")
                m.frames(90)
            b = m.vram(0, 0x3800)
            for n in range(1, ryc - 2):                               # rows moved up
                top = 7 * (ryc - n)                                    # the page above the replies
                if all(line(b, 0x2000, y) == line(a, 0x2000, y + 7 * n) for y in range(top)):
                    break
            else:
                self.fail("the page did not move up whole rows")
            self.assertGreater(top, 21)
            for y in range(top):
                self.assertEqual(line(b, 0, y), line(a, 0, y + 7 * n), "colours, line %d" % y)
            self.assertIn("F9 MENU", rows27(m, pet=True)[25])

    def test_40x25_col(self):
        """40x25 COL without the F18A: colours at >0000, patterns at >2000, a colour
        for each line of 8 pixels; PETSCII in the C64's colours on black, ANSI SGR
        colours; the disk buffers (>37D8 on) untouched; the entry in the file"""
        with self.machine() as m:
            disk_area = m.vram(0x37D8, 0x828)
            call(m, port=tc.RAW_PORT, choices={F_TYPE: 1, F_COLS: 2})  # 40x27 BW, 40x25 COL
            wait27(m, "RAW READY", pet=True)
            v = m.vregs()
            self.assertEqual((v[1] & 0x18, v[3], v[4]), (0, 0x7F, 0x07))
            m.type("PETSCII\r")
            wait27(m, "PETSCII DONE", pet=True)
            r = rows27(m, pet=True)
            self.assertEqual(r[0], "PETSCII TEST")
            self.assertEqual(r[4], "ABCDFGH")
            self.assertIn("127.0.0.1:2325 PETSCII", r[25])
            self.assertEqual(m.vram(4 * 8, 1)[0], 0xF1)                # white on black
            m.type("PETBIG\r")                                        # 25 rows scroll
            wait27(m, "BIG DONE", pet=True, max_frames=3600)
            m.frames(30)
            r = rows27(m, pet=True)
            self.assertEqual(r[23], "BIG DONE")
            self.assertEqual(r[22], "LINE 29")
            self.assertIn("F9 MENU", r[25])
            hang_up(m, lambda m, s: wait27(m, s, pet=True))
            self.assertEqual(m.vram(0x37D8, 0x828), disk_area)
            popup(m, name="Colour", choices={F_COLS: 3})               # ANSI: 64, 40x27, 40x25
            m.type("\rS")
            wait_for(m, "In the list.")
            self.save_file(m)
            self.assertIn(b"Colour|" + HOST.encode() + b"|TA C40x25 E0 N0 P0 S0", disk1(self.rig))
            self.load_file(m)
            m.type("\r")
            wait_for(m, "CONNECTION")
            self.assertIn("Screen ... < 40x25 COL >", rows(m)[9])
            disk_area = m.vram(0x37D8, 0x828)                          # after LOAD
            m.type("\r\r")
            wait27(m, "READY")
            r = rows27(m)
            self.assertEqual(r[3], "NAWS 40x25")
            self.assertIn("ANSI 40x25", r[25])
            m.type("ANSI\r")
            wait27(m, "ANSI DONE")
            r = rows27(m)
            self.assertEqual(r[2][29:34], "ROSSO")
            self.assertEqual(m.vram(256 + 24 * 8 + 6, 1)[0], 0x91)    # bold red: light red
            self.assertEqual(r[13][:11], "CPR ^[12;3R")
            hang_up(m, wait27)
            self.assertEqual(m.vregs()[1] & 0x18, 0x10)
            self.assertEqual(m.vram(0x37D8, 0x828), disk_area)

    def test_petscii_f18a(self):
        """PETSCII with the F18A: 40 x 25, 16 colours (the C64's palette), the status row
        written in screen codes on row 25"""
        with self.machine(vdp="F18A") as m:
            call(m, port=tc.RAW_PORT, choices={F_TYPE: 1})
            wait_pet(m, "RAW READY")
            v = m.vregs()
            self.assertEqual((v[0] & 4, v[1] & 0x18), (0, 0x10))       # 40-column text mode
            r = pet_rows(m, 26)
            self.assertIn("127.0.0.1:2325 PETSCII", r[25])
            self.assertIn("F9 MENU", r[25])
            m.type("PETSCII\r")
            wait_pet(m, "PETSCII DONE")
            self.assertEqual(attr40(m, 0, 0) >> 4, 1)                  # white
            self.assertEqual([attr40(m, 1, c) >> 4 for c in range(3)], [2, 5, 6])
            self.assertEqual(m.vram(0x2000 + 64 * 8, 8), bytes([0, 0, 0, 0xFC, 0, 0, 0, 0]))
            m.type("PETBIG\r")                                         # 25 rows scroll
            wait_pet(m, "BIG DONE")
            m.frames(30)
            r = pet_rows(m, 26)
            self.assertEqual(r[23], "BIG DONE")
            self.assertEqual(r[22], "LINE 29")
            self.assertIn("F9 MENU", r[25])
            hang_up(m, lambda m, s: wait_pet(m, s, 26))
            v = m.vregs()
            self.assertEqual((v[0] & 4, v[1] & 0x18), (0, 0x10))

    def test_viewdata(self):
        """Viewdata (Prestel) on the F18A: 40 x 24, serial attributes, mosaics, the
        UK characters, telnet"""
        with self.machine(vdp="F18A") as m:
            font = m.vram(0x800, 2048)
            call(m, choices={F_TYPE: 2})
            wait_vd(m, "READY")
            self.assertIn("127.0.0.1:2324 VIEWDATA", vd_rows(m, 25)[24])
            m.type("VIEWDATA")
            m.press("CTRL", "M")                                       # CR (ENTER sends _)
            wait_vd(m, "VIEWDATA DONE")
            m.frames(30)                                               # the rows after it drawn too
            r = vd_rows(m)
            self.assertEqual(r[0], "VIEWDATA TEST")
            self.assertEqual(r[1], " RED")
            self.assertEqual(attr40(m, 1, 1) >> 4, 1)                   # red
            self.assertEqual(m.vram(2 * 40, 5), bytes([0x20, 0x80 + 63, 0x80 + 1, ord("A"), 0x80 + 21]))
            self.assertEqual(m.vram(3 * 40, 5), bytes([0x20, 0x20, 0xC0 + 63, 0x20, 0x80 + 63]))
            self.assertEqual(r[4], "   BG")
            self.assertEqual(attr40(m, 4, 3), 0x74)                    # white on blue
            self.assertEqual(attr40(m, 4, 1), 0x44)                    # the new background
            self.assertEqual(r[5], "#_[{")
            p = lambda code: m.vram(0x2000 + code * 8, 8)
            self.assertEqual(p(0x23), font[156 * 8:156 * 8 + 8])       # the pound sign
            self.assertEqual(r[6], "        OK")                       # conceal
            self.assertEqual(m.vram(7 * 40, 5), bytes([0x20, 0xBF, 0xBF, 0xBF, 0x20]))   # hold
            self.assertEqual(r[8], " C1")
            seen = set()                                               # row 9: FLASH comes and goes
            for _ in range(24):
                seen.add(vd_rows(m)[9])
                m.frames(10)
            self.assertEqual(seen, {" FLASH STEADY", "       STEADY"})
            self.assertEqual(r[10], "  YX")
            self.assertEqual(r[23], "Z")                               # up from row 0: row 23
            self.assertEqual(p(0x80 + 63), bytes([0xFC] * 8))          # a full mosaic
            self.assertEqual(p(0xC0 + 63), bytes([0xD8, 0xD8, 0, 0xD8, 0xD8, 0, 0xD8, 0]))
            m.type("KEYS")
            m.press("CTRL", "M")
            wait_vd(m, "KEYS: Q")
            m.type("#*")
            m.press("ENTER")
            m.press("FCTN", "S")
            m.type("Q")
            wait_vd(m, "KEYS DONE")
            self.assertIn("5F 2A 5F 08", "\n".join(vd_rows(m)))
            hang_up(m, lambda m, s: wait_vd(m, s, 25))

    def test_viewdata_9918(self):
        """Viewdata without the F18A: 40 x 24 in two colours, raw TCP, the Italian set"""
        with self.machine() as m:
            font = m.vram(0x800, 2048)
            call(m, port=tc.RAW_PORT, choices={F_TYPE: 2, F_PROTO: 1, F_CHARSET: 1})
            wait_vd(m, "RAW READY")
            m.type("VIEWDATA")
            m.press("CTRL", "M")
            wait_vd(m, "VIEWDATA DONE")
            m.frames(30)                                               # the rows after it drawn too
            r = vd_rows(m)
            self.assertEqual(r[0], "VIEWDATA TEST")
            self.assertEqual(r[23], "Z")                               # 24 rows: no status row
            pat = lambda code: m.vram(0x800 + code * 8, 8)
            # the Italian set: [ is a degree sign, { an a with grave (as the menus' font)
            self.assertEqual(pat(0x7B), bytes(font[133 * 8:133 * 8 + 8]))
            self.assertEqual(pat(0x5B), bytes(font[248 * 8:248 * 8 + 8]))
            hang_up(m, wait_vd)
            self.assertEqual(pat(0x7B), bytes(font[0x7B * 8:0x7B * 8 + 8]))   # the menus' font back

    def test_old_firmware(self):
        """the firmware of main (no terminal commands): the ROM says so"""
        with tempfile.TemporaryDirectory() as d:
            sk = os.path.join(d, "APEDSK99_012s")
            arch = subprocess.run(["git", "-C", REPO, "archive", "8878dec", "Arduino/APEDSK99_012s"],
                                  capture_output=True)
            if arch.returncode:
                self.skipTest("git archive 8878dec failed")
            subprocess.run(["tar", "-x", "-C", d], input=arch.stdout, check=True)
            os.rename(os.path.join(d, "Arduino", "APEDSK99_012s"), sk)
            server = os.path.join(d, "firmware_server")
            subprocess.check_call([os.path.join(REPO, "harness", "cosim", "build.sh"), server, sk])
            path, opts = self.rig.card()
            opts = dict(opts, server=server)
            with power_on(ROM, disk="NONE", cards=[(path, opts)]) as m:
                m.menu(2)
                wait_for(m, "has no terminal", 300)
                m.type(" ")                                            # back to the title
                m.frames(120)
                m.menu(4)                                              # the commander
                wait_for(m, "APEDSK COMMANDER", 300)                   # needs no network


    def test_4ados(self):
        """3 FOR APEDSK 4ADOS: the GROM's menu selects bank 8 (4A DOS APEDSK's ROM),
        its APEDSK99 commands answer, ADSR too (4A DOS starts again with the
        other DSR); Q resets with bank 8 still selected, and the
        menu, being in the GROM, still starts the terminal and the commander"""
        with power_on(ROM, disk="NONE", cards=[self.rig.card()]) as m:
            m.frames(200)
            m.type(" ")
            m.frames(100)
            self.assertEqual([r.strip() for r in rows(m) if "FOR" in r][-3:],
                             ["2 FOR APEDSK TERMINAL", "3 FOR APEDSK 4ADOS", "4 FOR APEDSK COMMANDER"])
            m.menu(3)
            wait_for(m, "+ APEDSK99 commands", 900)
            wait_for(m, "DSK1.>", 300)
            m.type("SMAP\r")
            wait_for(m, "1=DISKS/_APEDSK1", 600)
            shutil.copy(os.path.join(tc.REPO, "SD", "APEDSKPR.DSR"), self.rig.sd)
            m.type("CLS\r")
            m.frames(60)
            m.type("ADSR APEDSKPR\r", wait=None)                      # the DSR changed, 4A DOS again
            m.frames(900)
            wait_for(m, "DSK1.>", 300)
            self.assertEqual(m.ram(0x4049, 1), b"p")                  # v12p: APEDSKPR
            m.type("Q\r")
            m.frames(300)
            m.type(" ")
            m.frames(100)
            m.menu(2)
            wait_for(m, "BBS LIST", 600)
            m.press("FCTN", "=")
            m.frames(300)
            m.type(" ")
            m.frames(100)
            m.menu(4)
            wait_for(m, "Help", 900)

    def test_no_apedsk(self):
        """no APEDSK99 in the box: a message, the card never touched, any key back"""
        with power_on(ROM, disk="NONE", cards=[]) as m:
            m.menu(2)
            wait_for(m, "APEDSK99 is not in the expansion box.", 300)
            self.assertIn("APEDSK99_012n", rows(m)[9])
            self.assertEqual(rows(m)[3].strip(), "The terminal cannot start:")
            m.type(" ")
            m.frames(120)
            m.menu(4)                                                  # the commander too
            wait_for(m, "APEDSK99 is not in the expansion box.", 300)
            r = rows(m)
            self.assertEqual(r[0].strip(), "APEDSK COMMANDER")
            self.assertEqual(r[3].strip(), "The commander cannot start:")
            self.assertEqual(r[9].strip(), "")                         # no firmware lines

    # --- APEDSK COMMANDER (banks 4-7) -------------------------------------
    def commander(self, rom=ROM, dsr=None, server=None):
        """the commander on an SD card with GIOCHI/ (GAMES1: volume TI-GAMES, a
        DIS/VAR 80 file, a TI BASIC program, an E/A 5 program; TOOLS) and an
        empty ARCHIVIO/; BLANK.DSK on the FTP server"""
        if not cm_fixtures():
            self.skipTest("xdt99 not found (XDT99): the disk images of the commander's tests")
        g = os.path.join(self.rig.sd, "GIOCHI")
        if not os.path.isdir(g):                                       # (once for the rig)
            os.makedirs(g)
            for f in ("GAMES1.DSK", "TOOLS.DSK"):
                shutil.copy(os.path.join(CM_DIR, f), g)
            os.makedirs(os.path.join(self.rig.sd, "ARCHIVIO"))
            shutil.copy(os.path.join(CM_DIR, "BLANK.DSK"), self.rig.ftp)
        card = self.rig.card()
        if server:
            card = (card[0], dict(card[1], server=server))
        m = cm_patch(power_on(rom, disk="NONE", cards=[card]))
        m.menu(4)
        wait_for(m, "APEDSK COMMANDER", 300)
        m.frames(60)
        return m

    def cm_folder(self, m, name):
        """from the folder the commander starts in (DISKS) to the root, then into name"""
        m.press("FCTN", "E")
        m.frames(20)
        m.type("\r")
        cm_wait(m, "SD / ")
        cm_cursor(m, name + "/")
        m.type("\r")
        cm_wait(m, name + "/ ")

    def cm_mount(self, m, image, disk):
        cm_cursor(m, image)
        m.type("\r")
        cm_wait(m, "? 1,2,3 disk, other key NO")
        self.assertEqual(cm_rows(m)[20].upper(), ("Mount %s? 1,2,3 disk, other key NO" % image).upper())
        m.type(str(disk))
        cm_wait(m, "%d:%s" % (disk, image))

    def test_commander_panels(self):
        """the third entry of the TI menu: the mounted disks, the folders of the root
        in order, a folder's images, mounting (and the image already mounted), the
        catalog of the right panel, the frames, FCTN+= back to the title screen"""
        with power_on(ROM, disk="NONE", cards=[self.rig.card()]) as m0:
            m0.frames(120)
            title = m0.screenshot()
        with self.commander() as m:
            r = cm_rows(m)
            self.assertEqual(r[0].rstrip(), " APEDSK COMMANDER               AID Help")
            self.assertEqual(r[1].split(), ["1:_APEDSK1", "2:_APEDSK2", "3:_APEDSK3"])
            self.assertIn("DISKS/", r[2][:14])
            self.assertIn("DSK1 APEDSK1", r[2][14:])
            self.assertEqual([x[1:13].strip() for x in r[3:8]], ["..", "NETTEST", "_APEDSK1 1", "_APEDSK2 2", "_APEDSK3 3"])
            self.assertEqual(r[22].rstrip(), " FCTN A-Action M-Move C-Copy N-New")
            self.assertEqual(r[0].rstrip(), " APEDSK COMMANDER               AID Help")
            self.assertEqual(m.vram(2 * 40, 1)[0], 0xC9)                 # left active: double
            self.assertEqual(m.vram(2 * 40 + 14, 1)[0], 0xDA)
            self.cm_folder(m, "GIOCHI")
            r = cm_rows(m)
            self.assertEqual([x[1:13].strip() for x in r[3:6]], ["..", "GAMES1", "TOOLS"])
            self.assertIn("2 images", r[19])
            self.cm_mount(m, "GAMES1", 2)
            r = cm_rows(m)
            self.assertIn("DSK2 TI-GAMES", r[2])
            self.assertEqual([x[15:39].rstrip() for x in r[3:6]],
                             ["[ ] PROG       PRG   2", "[ ] README     D/V   2", "[ ] RUNME      PRG   2"])
            self.assertIn("GAMES1   2", r[4])
            m.type("\r")                                               # mounted already
            cm_wait(m, "GAMES1: image already mounted on DSK2")
            m.press("FCTN", "D")
            m.frames(30)
            self.assertEqual(m.vram(2 * 40 + 14, 1)[0], 0xC9)            # right active
            self.assertEqual(cm_rows(m)[22].rstrip(), "CTRL C-Copy X-Cut V-Paste D-Del R-Ren")
            self.assertEqual(cm_rows(m)[23].rstrip(), "       SPACE-View ENTER-Run P-Prot L-Prt")
            m.press("FCTN", "1")
            cm_wait(m, "DSK1 APEDSK1")
            m.press("FCTN", "=")
            m.frames(120)
            self.assertEqual(m.screenshot(), title)

    def test_commander_files(self):
        """the right panel: [x], copy and paste to another disk (overwrite asked),
        rename, protect, delete (a protected file is not), the disk's
        information and its volume name"""
        with self.commander() as m:
            self.cm_folder(m, "GIOCHI")
            self.cm_mount(m, "GAMES1", 2)
            m.press("FCTN", "D")
            m.frames(20)
            m.press("FCTN", "2")
            cm_wait(m, "DSK2 TI-GAMES")
            m.type(" ")                                                # PROG, README
            m.type(" ")
            self.assertTrue(cm_rows(m)[3][15:18] == "[x]" and cm_rows(m)[4][15:18] == "[x]")
            m.press("CTRL", "C")
            cm_wait(m, "Copied: 2 files from DSK2")
            m.press("FCTN", "2")                                       # not on the same disk
            m.press("CTRL", "V")
            cm_wait(m, "Not on the same disk.")
            m.press("FCTN", "1")
            cm_wait(m, "DSK1 APEDSK1")
            d1 = os.path.join(self.rig.sd, "DISKS", "_APEDSK1.DSK")
            m.press("CTRL", "V")                                       # every change asked first
            cm_yes(m, "Paste 2 files on DSK1? Y/N", "N")
            self.assertEqual(cm_files(d1), [])
            m.press("CTRL", "V")
            cm_yes(m, "Paste 2 files on DSK1? Y/N")
            cm_wait(m, "Done.", 900)
            self.assertEqual(cm_files(d1), ["PROG", "README"])
            self.assertEqual(cm_extract(d1, "README"), cm_extract(os.path.join(self.rig.sd, "GIOCHI", "GAMES1.DSK"), "README"))
            m.press("CTRL", "V")
            cm_yes(m, "Paste 2 files on DSK1? Y/N")
            cm_wait(m, "PROG exists. Overwrite? Y/N")
            m.type("N")
            cm_wait(m, "README exists. Overwrite? Y/N")
            m.type("N")
            cm_wait(m, "Done.")
            m.press("CTRL", "R")                                       # PROG -> PROG2
            cm_wait(m, "New name:")
            m.type("PROG2\r")
            cm_yes(m, "Rename PROG to PROG2? Y/N")
            cm_wait(m, "[ ] PROG2")
            m.press("CTRL", "P")
            cm_yes(m, "Protect/unprotect PROG2? Y/N")
            cm_wait(m, "PRG   2 P")
            self.assertEqual(cm_files(d1), ["PROG2", "README"])
            m.press("CTRL", "D")
            cm_wait(m, "Delete PROG2? Y/N")
            m.type("Y")
            cm_wait(m, "PROG2: error")                                  # protected
            m.press("FCTN", "X")
            m.frames(20)
            m.press("CTRL", "D")
            cm_wait(m, "Delete README? Y/N")
            m.type("Y")
            m.frames(200)
            self.assertEqual(cm_files(d1), ["PROG2"])
            m.press("FCTN", "I")
            cm_wait(m, "Protected")
            r = cm_rows(m)
            self.assertIn("APEDSK1", r[7])
            self.assertIn("DISKS/_APEDSK1", r[8])
            self.assertIn("718  free 716", r[9])
            m.type("N")
            cm_wait(m, "Volume name:")
            m.type("MINE\r")
            cm_yes(m, "Rename the volume to MINE? Y/N")
            cm_wait(m, "DSK1 MINE")
            with open(d1, "rb") as f:
                self.assertEqual(f.read(10), b"MINE      ")
            g1 = os.path.join(self.rig.sd, "GIOCHI", "GAMES1.DSK")       # CTRL-X: cut, so moved
            m.press("FCTN", "2")
            cm_wait(m, "DSK2 TI-GAMES")
            m.press("FCTN", "X")
            m.press("FCTN", "X")
            m.frames(20)
            m.press("CTRL", "X")                                       # RUNME
            cm_wait(m, "Cut: 1 files from DSK2")
            m.press("FCTN", "1")
            cm_wait(m, "DSK1 MINE")
            m.press("CTRL", "V")
            cm_yes(m, "Move RUNME to DSK1? Y/N")
            cm_wait(m, "Done.", 900)
            self.assertEqual(cm_files(d1), ["PROG2", "RUNME"])
            self.assertEqual(cm_files(g1), ["PROG", "README"])
            m.press("CTRL", "V")
            cm_wait(m, "Nothing copied: C first.")

    def test_commander_view(self):
        """T: a DIS/VAR file as text, a TI BASIC program listed, H the hexadecimal;
        X: a BASIC program is not run, an E/A 5 program is"""
        with self.commander() as m:
            self.cm_folder(m, "GIOCHI")
            self.cm_mount(m, "GAMES1", 2)
            m.press("FCTN", "D")
            m.frames(20)
            m.press("FCTN", "X")
            m.frames(20)
            m.press("CTRL", "SPACE")                                   # README
            cm_wait(m, "DSK2.README")
            r = cm_rows(m)
            self.assertEqual(r[2:4], [" HELLO FROM THE TI", " SECOND LINE OF TEXT"])
            self.assertIn("Lines 1-2 of 2", r[22])
            m.press("FCTN", "9")
            cm_wait(m, "APEDSK COMMANDER")
            m.press("FCTN", "E")
            m.frames(20)
            m.press("CTRL", "SPACE")                                   # PROG
            cm_wait(m, "DSK2.PROG")
            r = cm_rows(m)
            self.assertIn("BASIC", r[0])
            self.assertEqual(r[2:6], [" 100 REM  HELLO", ' 110 PRINT "A,B";X$;TAB(5)',
                                      " 120 IF A>=10 THEN 100 ELSE 130", " 130 FOR I=1 TO 2 STEP 1:: NEXT I"])
            self.assertIn("H-HEX", cm_rows(m)[23])
            m.type("H")
            cm_wait(m, "H-TXT")                                        # the other mode now
            self.assertEqual(cm_rows(m)[2], " 0000 00 13 37 95 37 86 37 D7 ..7.7.7.")
            m.press("FCTN", "9")
            cm_wait(m, "APEDSK COMMANDER")
            m.press("CTRL", "ENTER")
            cm_wait(m, "A BASIC program: run it from BASIC.")
            m.press("FCTN", "X")
            m.frames(20)
            m.press("FCTN", "X")
            m.frames(20)
            m.press("CTRL", "ENTER")                                   # RUNME: E/A 5
            cm_yes(m, "Run EA5 file RUNME? Y/N")
            for _ in range(60):
                if "EA5 RUN OK" in "".join(m.screen_text()):
                    break
                m.frames(10)
            self.assertIn("EA5 RUN OK", "".join(m.screen_text()))

    def test_commander_ea3(self):
        """CTRL-ENTER: an E/A 3 object file (normal, compressed) asked "Run EA3 file
        NAME? Y/N", loaded at >A000, its REF VMBW resolved, run; N: nothing; a REF
        the loader does not know: said, then the commander again"""
        for name, ok in (("OBJ", True), ("OBJC", True), ("OBJR", False)):
            with self.commander() as m:
                self.cm_folder(m, "GIOCHI")
                self.cm_mount(m, "TOOLS", 2)
                m.press("FCTN", "D")
                for _ in range(["OBJ", "OBJC", "OBJR"].index(name)):
                    m.press("FCTN", "X")
                m.press("CTRL", "ENTER")
                if name == "OBJ":
                    cm_yes(m, "Run EA3 file OBJ? Y/N", "N")
                    m.frames(30)
                    self.assertNotIn("Run EA3", cm_rows(m)[20])
                    m.press("CTRL", "ENTER")
                cm_yes(m, "Run EA3 file %s? Y/N" % name)
                if ok:
                    for _ in range(90):
                        if "EA3 RUN OK" in "".join(m.screen_text()):
                            break
                        m.frames(10)
                    self.assertIn("EA3 RUN OK", m.screen_text()[0])
                else:
                    cm_wait(m, "Unknown REF (a key):", 900)
                    self.assertIn("DSRLNK", cm_rows(m)[23])
                    m.type(" ")
                    cm_wait(m, "AID Help", 900)

    def test_commander_original_firmware(self):
        """Jochen Buur's firmware 0.12s, as imported (2dfc36d): its SMAP lists one folder
        a row, ending with '/'; the commander reads both forms"""
        with tempfile.TemporaryDirectory() as d:
            sk = os.path.join(d, "APEDSK99_012s")
            arch = subprocess.run(["git", "-C", REPO, "archive", "2dfc36d", "Arduino/APEDSK99_012s"],
                                  capture_output=True)
            if arch.returncode:
                self.skipTest("git archive 2dfc36d failed")
            subprocess.run(["tar", "-x", "-C", d], input=arch.stdout, check=True)
            os.rename(os.path.join(d, "Arduino", "APEDSK99_012s"), sk)
            server = os.path.join(d, "firmware_server")
            subprocess.check_call([os.path.join(REPO, "harness", "cosim", "build.sh"), server, sk])
            with self.commander(server=server) as m:
                m.press("FCTN", "E")
                m.frames(20)
                m.type("\r")
                cm_wait(m, "SD / ")
                left = [r[2:12].rstrip() for r in cm_rows(m)[3:6]]
                self.assertEqual(left, ["ARCHIVIO/", "DISKS/", "GIOCHI/"])
                cm_cursor(m, "GIOCHI/")
                m.type("\r")
                cm_wait(m, "GIOCHI/ ")
                self.cm_mount(m, "GAMES1", 2)
                m.press("FCTN", "2")
                cm_wait(m, "DSK2 TI-GAMES")
                self.assertIn("README", "".join(cm_rows(m)))

    def test_commander_loading(self):
        """the start: "COMMANDER IS LOADING", then the font of 4A DOS (font4ados.py) on
        32-126 and the inverse characters made from it"""
        import font4ados, inverse
        with power_on(ROM, disk="NONE", cards=[self.rig.card()]) as m:
            m.menu(4)
            wait_for(m, "COMMANDER IS LOADING", 300)
            self.assertIn("PLEASE WAIT...", rows(m)[13])
            wait_for(m, "APEDSK COMMANDER", 600)
            pat = lambda code: m.vram(0x800 + code * 8, 8)
            for ch in "Ag_;~":
                self.assertEqual(pat(ord(ch)), bytes.fromhex(font4ados.FONT[ch]), ch)
            inv = dict(inverse.pairs())
            a = bytes.fromhex(font4ados.FONT["A"])
            self.assertEqual(pat(inv[ord("A")]), bytes(b ^ 0xFF for b in a))

    def test_commander_filter(self):
        """a folder of 121 images (more than the 96 of before), all listed; FCTN-F starts
        the filter, which keeps the images starting with what is typed, FCTN-S one
        back, FCTN-4 empty, ENTER keeps it, ENTER with nothing typed or FCTN-9 the
        whole list; SHIFT FCTN-X / E a page; FCTN-9 the root"""
        many = os.path.join(self.rig.sd, "MOLTE")
        if not os.path.isdir(many):
            os.makedirs(many)
            if not cm_fixtures():
                self.skipTest("xdt99 not found (XDT99): the disk images of the commander's tests")
            for i in range(1, 121):
                shutil.copy(os.path.join(CM_DIR, "BLANK.DSK"), os.path.join(many, "IMG%03d.DSK" % i))
            shutil.copy(os.path.join(CM_DIR, "BLANK.DSK"), os.path.join(many, "ZETA.DSK"))
        foot = lambda m: cm_rows(m)[19][1:13]
        with self.commander() as m:
            self.cm_folder(m, "MOLTE")
            cm_wait(m, "121 images", 600)
            m.press("FCTN", "F")                                       # FCTN-F starts it
            cm_wait(m, "Filter: _")
            m.type("2")                                                # none: an empty list
            cm_wait(m, "Filter: 2_")
            self.assertIn("0 images", foot(m))
            m.press("FCTN", "S")                                       # back: all, no ".."
            cm_wait(m, "Filter: _")
            self.assertIn("121 images", foot(m))
            self.assertEqual(cm_rows(m)[3][2:8], "IMG001")
            m.type("IMG1")
            cm_wait(m, "Filter: IMG1_")
            self.assertIn("21 images", foot(m))
            self.assertEqual(cm_rows(m)[3][2:8], "IMG100")
            m.type("2")
            cm_wait(m, "Filter: IMG12_")
            self.assertIn("1 images", foot(m))
            self.assertEqual(cm_rows(m)[3][2:8], "IMG120")             # after the 96th
            m.press("FCTN", "S")
            cm_wait(m, "Filter: IMG1_")
            self.assertIn("21 images", foot(m))
            m.press("FCTN", "4")                                       # CLEAR: empty
            cm_wait(m, "Filter: _")
            self.assertIn("121 images", foot(m))
            self.assertEqual(cm_rows(m)[3][2:8], "IMG001")             # no ".."
            m.type("Z")
            cm_wait(m, "Filter: Z_")
            m.type("\r")                                               # kept
            m.frames(30)
            self.assertNotIn("Filter", cm_rows(m)[20])
            self.assertIn("1 images", foot(m))
            self.assertEqual(cm_rows(m)[3][2:6], "ZETA")
            m.type("\r")                                               # the keys work on it
            cm_yes(m, "Mount ZETA? 1,2,3 disk, other key NO", "3")
            cm_wait(m, "3:ZETA", 600)
            m.press("FCTN", "F")
            m.type("Z")
            cm_wait(m, "Filter: Z_")
            m.press("FCTN", "9")                                       # FCTN-9: all again
            m.frames(30)
            self.assertIn("121 images", foot(m))
            m.press("FCTN", "F")
            m.type("I")
            cm_wait(m, "Filter: I_")
            m.press("FCTN", "S")
            cm_wait(m, "Filter: _")
            m.type("\r")                                               # nothing typed: all again
            m.frames(30)
            self.assertIn("121 images", foot(m))
            self.assertEqual(cm_rows(m)[3][2:4], "..")
            m.press("FCTN", "SHIFT", "X")                              # a page down
            m.frames(20)
            self.assertEqual(cm_rows(m)[20][1:7], "IMG016")
            m.press("FCTN", "SHIFT", "X")
            m.frames(20)
            self.assertEqual(cm_rows(m)[20][1:7], "IMG032")
            m.press("FCTN", "SHIFT", "E")
            m.frames(20)
            self.assertEqual(cm_rows(m)[20][1:7], "IMG016")
            m.press("FCTN", "9")                                       # the root
            cm_wait(m, "SD / ", 600)

    def test_commander_dsr(self):
        """FCTN-R: the DSR typed by name (ADSR); the firmware restarts, the commander waits
        off the card and starts again; with APEDSKPR, L prints to PIO; a name that
        is not on the SD card: an error, no restart"""
        std = os.environ.get("APEDSK_DSR", "APEDSK99.DSR") == "APEDSK99.DSR"
        with self.commander() as m:
            shutil.copy(os.path.join(tc.REPO, "SD", "APEDSKPR.DSR"), self.rig.sd)
            self.cm_folder(m, "GIOCHI")
            self.cm_mount(m, "GAMES1", 2)

            def readme():
                m.press("FCTN", "2")
                cm_wait(m, "DSK2 TI-GAMES")
                m.press("FCTN", "X")
                m.frames(20)

            def dsr(name):
                m.press("FCTN", "R")
                cm_wait(m, "DSR file (no .DSR):")
                m.type(name + "\r")

            if std:                                                    # no PIO in the standard DSR
                readme()
                m.press("CTRL", "L")
                cm_wait(m, "No such device.", 600)
            dsr("NOPE")
            cm_wait(m, "DSR not found.", 900)
            dsr("APEDSKPR")
            m.frames(400)                                              # 3 s off the card, then again
            cm_wait(m, "APEDSK COMMANDER", 600)
            # the firmware restarted: the default images and folder, as after CALL ADSR
            self.assertIn("2:_APEDSK2", cm_rows(m)[1])
            self.assertIn("DISKS/", cm_rows(m)[2])
            self.cm_folder(m, "GIOCHI")
            self.cm_mount(m, "GAMES1", 2)
            readme()
            m.press("CTRL", "L")                                       # README to PIO
            cm_wait(m, "Printed to PIO.", 1200)
            with open(os.path.join(self.rig.sd, "PRINT.TXT"), "rb") as f:
                self.assertIn(b"HELLO FROM THE TI", f.read())
            dsr("APEDSK99")                                            # and back
            m.frames(400)
            cm_wait(m, "APEDSK COMMANDER", 600)
            self.assertIn("2:_APEDSK2", cm_rows(m)[1])
            if std:
                self.cm_folder(m, "GIOCHI")
                self.cm_mount(m, "GAMES1", 2)
                readme()
                m.press("CTRL", "L")
                cm_wait(m, "No such device.", 600)

    def test_commander_images(self):
        """the left panel: protect, rename (NDSK, so the volume too), copy and move
        to another folder through the FTP server (TEMP; the volume name kept, the
        original deleted last), a new image from BLANK, FTP put, delete"""
        sd = self.rig.sd
        with self.commander() as m:
            self.cm_folder(m, "GIOCHI")
            self.cm_mount(m, "GAMES1", 3)
            cm_action(m, 2)                                            # Protect
            cm_yes(m, "Protect GAMES1? Y/N")
            cm_wait(m, "1S/SD P")
            self.assertIn("free P", cm_rows(m)[19])
            m.press("FCTN", "M")                                       # protected: not moved
            cm_wait(m, "Protected image.")
            cm_action(m, 2)
            cm_yes(m, "Unprotect GAMES1? Y/N")
            m.frames(200)
            m.press("FCTN", "M")
            cm_wait(m, "To the folder:")
            cm_pick(m, "ARCHIVIO/")
            m.type("\r")
            cm_yes(m, "Move GAMES1 to ARCHIVIO? Y/N")
            cm_wait(m, "Done.", 2000)
            self.assertEqual(sorted(os.listdir(os.path.join(sd, "GIOCHI"))), ["TOOLS.DSK"])
            self.assertEqual(sorted(os.listdir(os.path.join(sd, "ARCHIVIO"))), ["GAMES1.DSK"])
            with open(os.path.join(sd, "ARCHIVIO", "GAMES1.DSK"), "rb") as f:
                self.assertEqual(f.read(10), b"TI-GAMES  ")               # the volume kept
            self.assertEqual(cm_files(os.path.join(sd, "ARCHIVIO", "GAMES1.DSK")), ["PROG", "README", "RUNME"])
            self.assertIn("TEMP.DSK", os.listdir(self.rig.ftp))
            self.cm_mount(m, "TOOLS", 2)
            m.press("FCTN", "C")                                       # copy: both
            cm_wait(m, "To the folder:")
            cm_pick(m, "ARCHIVIO/")
            m.type("\r")
            cm_yes(m, "Copy TOOLS to ARCHIVIO? Y/N")
            cm_wait(m, "Done.", 2000)
            self.assertEqual(sorted(os.listdir(os.path.join(sd, "ARCHIVIO"))), ["GAMES1.DSK", "TOOLS.DSK"])
            self.assertIn("TOOLS.DSK", os.listdir(os.path.join(sd, "GIOCHI")))
            cm_action(m, 1)                                            # Rename
            cm_wait(m, "New name:")
            m.type("TEMP\r")
            cm_wait(m, "TEMP and BLANK are reserved names.")
            cm_action(m, 1)
            cm_wait(m, "New name:")
            m.type("UTIL\r")
            cm_yes(m, "Rename TOOLS to UTIL? Y/N")
            cm_wait(m, "2:UTIL")
            with open(os.path.join(sd, "GIOCHI", "UTIL.DSK"), "rb") as f:
                self.assertEqual(f.read(10), b"UTIL      ")
            m.press("FCTN", ",")
            cm_yes(m, "Send UTIL to the FTP server? Y/N")
            cm_wait(m, "UTIL sent to the FTP server.")
            self.assertIn("UTIL.DSK", os.listdir(self.rig.ftp))
            m.press("FCTN", "N")
            cm_wait(m, "New name:")
            m.type("NEWONE\r")
            cm_yes(m, "Create the image NEWONE? Y/N")
            cm_wait(m, "Mount NEWONE? 1,2,3")
            m.type("1")
            cm_wait(m, "1:NEWONE", 900)
            self.assertEqual(sorted(os.listdir(os.path.join(sd, "GIOCHI"))), ["NEWONE.DSK", "UTIL.DSK"])
            cm_cursor(m, "UTIL")
            cm_action(m, 0)                                            # Delete
            cm_wait(m, "UTIL is on DSK2. Delete UTIL? Y/N")
            m.type("Y")
            cm_wait(m, "2:-")
            self.assertEqual(sorted(os.listdir(os.path.join(sd, "GIOCHI"))), ["NEWONE.DSK"])
            m.press("FCTN", ".")                                       # and back from the FTP server
            cm_wait(m, "Get from FTP:")
            m.type("UTIL\r")
            cm_yes(m, "Get UTIL from the FTP server? Y/N")
            cm_wait(m, "UTIL", 900)
            m.frames(100)
            self.assertEqual(sorted(os.listdir(os.path.join(sd, "GIOCHI"))), ["NEWONE.DSK", "UTIL.DSK"])

    def test_commander_favourites(self):
        """F: a favourite added (A), saved to DSK1.APEFAV, read again at the start,
        mounted from the list; the help (AID)"""
        with self.commander() as m:
            self.cm_folder(m, "GIOCHI")
            cm_cursor(m, "TOOLS")
            m.press("FCTN", "H")
            cm_wait(m, "Favourites")
            m.type("A")
            cm_wait(m, "Mount GIOCHI/TOOLS? 1,2,3")
            m.type("3")
            cm_wait(m, "GIOCHI/TOOLS")
            m.type("S")
            cm_yes(m, "Save to DSK1.APEFAV? Y/N")
            cm_wait(m, "Saved to DSK1.APEFAV.")
            self.assertEqual(cm_extract(os.path.join(self.rig.sd, "DISKS", "_APEDSK1.DSK"), "APEFAV").strip(),
                             b"GIOCHI/TOOLS 3")
        with self.commander() as m:                                    # read at the start
            m.press("FCTN", "H")
            cm_wait(m, "GIOCHI/TOOLS")
            m.type("\r")
            cm_wait(m, "3:TOOLS")
            m.press("FCTN", "7")
            cm_wait(m, "APEDSK COMMANDER - keys")
            m.type(" ")
            cm_wait(m, "3:TOOLS")


# --- the commander's disk images (xdm99, xas99 of XDT99) and its screen ---
CM_DIR = os.path.join(tempfile.gettempdir(), "apedsk-commander-fixtures-2")
CM_PROG = bytes.fromhex(              # SAVE of TI BASIC: 100 REM HELLO ... 130 FOR I=1 TO 2 STEP 1::NEXT I
    "00133795378637d700823797007837ab006e37bd006437cf138c49bec80131b1"
    "c80132b2c80131b5b5964900118441c0bec8023130b0c9006481c9008200119c"
    "c703412c42b45824b4fcb7c80135b600099a2048454c4c4f2000")
CM_EA5 = """       AORG >A000
START  LWPI >8300
       LI   R0,>40A0
       SWPB R0
       MOVB R0,@>8C02
       SWPB R0
       MOVB R0,@>8C02
       LI   R1,MSG
L1     MOVB *R1+,R2
       JEQ  L2
       MOVB R2,@>8C00
       JMP  L1
L2     JMP  L2
MSG    TEXT 'EA5 RUN OK'
       BYTE 0
       END
"""


CM_EA3 = """       DEF  START
       REF  VMBW
START  LWPI WS
       CLR  R0
       LI   R1,MSG
       LI   R2,10
       BLWP @VMBW
L2     JMP  L2
WS     BSS  32
MSG    TEXT 'EA3 RUN OK'
       END
"""
CM_EA3R = """       DEF  START
       REF  DSRLNK
START  BLWP @DSRLNK
       END
"""


def cm_tool(name):
    x = os.environ.get("XDT99")
    return os.path.join(x, name) if x and os.path.isfile(os.path.join(x, name)) else None


def cm_fixtures():
    """the disk images, made once with xdm99 and xas99"""
    xdm, xas = cm_tool("xdm99.py"), cm_tool("xas99.py")
    if not xdm or not xas:
        return False
    if os.path.isfile(os.path.join(CM_DIR, "BLANK.DSK")):
        return True
    os.makedirs(CM_DIR, exist_ok=True)
    def run(*a):
        subprocess.run([sys.executable] + list(a), cwd=CM_DIR, check=True, capture_output=True)
    with open(os.path.join(CM_DIR, "readme.txt"), "w") as f:
        f.write("HELLO FROM THE TI\nSECOND LINE OF TEXT\n")
    with open(os.path.join(CM_DIR, "prog.bin"), "wb") as f:
        f.write(CM_PROG)
    with open(os.path.join(CM_DIR, "ea5.a99"), "w") as f:
        f.write(CM_EA5)
    run(xas, "-R", "-i", "ea5.a99", "-o", "RUNME")
    run(xdm, "GAMES1.DSK", "--initialize", "SSSD", "-n", "TI-GAMES")
    run(xdm, "GAMES1.DSK", "-a", "readme.txt", "-n", "README", "-f", "DIS/VAR80")
    run(xdm, "GAMES1.DSK", "-a", "prog.bin", "-n", "PROG", "-f", "PROGRAM")
    run(xdm, "GAMES1.DSK", "-a", "RUNME", "-f", "PROGRAM")
    run(xdm, "TOOLS.DSK", "--initialize", "DSSD", "-n", "TOOLS")
    for name, text, opts in (("OBJ", CM_EA3, []), ("OBJC", CM_EA3, ["-C"]), ("OBJR", CM_EA3R, [])):
        with open(os.path.join(CM_DIR, name.lower() + ".a99"), "w") as f:
            f.write(text)
        run(xas, "-R", *opts, name.lower() + ".a99", "-o", name)
        run(xdm, "TOOLS.DSK", "-a", name, "-f", "DIS/FIX80")
    run(xdm, "BLANK.DSK", "--initialize", "DSSD", "-n", "BLANK")
    return True


def cm_files(dsk):
    out = subprocess.run([sys.executable, cm_tool("xdm99.py"), dsk], capture_output=True, text=True).stdout
    return [line.split()[0] for line in out.splitlines()[2:] if line.strip()]


def cm_extract(dsk, name):
    return subprocess.run([sys.executable, cm_tool("xdm99.py"), dsk, "-e", name, "-o", "-"],
                          capture_output=True).stdout


CM_BOX = {0xC4: "-", 0xB3: "|", 0xDA: "+", 0xBF: "+", 0xC0: "+", 0xD9: "+", 0xC9: "#", 0xBB: "#",
          0xC8: "#", 0xBC: "#", 0xCD: "=", 0xBA: "|", 0xDB: "#", 0xB0: "."}
CM_INV = {code: chr(ch) for ch, code in inverse.pairs()}


def cm_rows(m):
    """the 40-column screen as text, inverse characters as the normal ones"""
    out = []
    for r in range(24):
        out.append("".join(CM_INV.get(b) or (chr(b) if 32 <= b < 127 else CM_BOX.get(b, "?"))
                           for b in m.vram(r * 40, 40)).rstrip())
    return out


def cm_patch(m):
    """m.press waits first for the commander to read the keys (KSCAN), as
    m.type does: a key pressed while it works would be lost"""
    press = m.press

    def waiting(*names, **kw):
        m.wait_input()
        press(*names, **kw)
    m.press = waiting
    return m


def cm_action(m, n):
    """FCTN-A: the action n (0 Delete, 1 Rename, 2 Protect) chosen in the box"""
    m.press("FCTN", "A")
    cm_wait(m, "Action")
    for _ in range(n):
        m.press("FCTN", "X")
        m.frames(10)
    m.press("ENTER")
    m.frames(10)


def cm_yes(m, question, answer="Y"):
    """the question on the information row, answered; Y: "Please wait..." """
    cm_wait(m, question)
    m.press(answer)                       # (not type: Y may start a program, no KSCAN after)
    m.frames(10)


def cm_wait(m, text, max_frames=600):
    for _ in range(max_frames // 10):
        if any(text.upper() in r.upper() for r in cm_rows(m)):  # (inverse: capitals)
            return
        m.frames(10)
    raise AssertionError("%r not on the screen: %s" % (text, [r for r in cm_rows(m) if r.strip()]))


def cm_cursor(m, name):
    """the cursor of the left panel (an inverse entry) to name"""
    def entries():
        return [(r, m.vram(r * 40 + 1, 12)) for r in range(3, 19)]
    for _ in range(20):
        rows = cm_rows(m)
        cur = [r for r, b in entries() if b[0] in CM_INV]
        want = [r for r in range(3, 19) if rows[r][1:13].split() and rows[r][1:13].split()[0] == name]
        if not want:
            raise AssertionError("%s not in the left panel: %s" % (name, rows[3:19]))
        if cur and cur[0] == want[0]:
            return
        m.press("FCTN", "X" if not cur or cur[0] < want[0] else "E")
        m.frames(20)
    raise AssertionError("the cursor did not reach " + name)


def cm_pick(m, name):
    """the box of the folders: down to name"""
    for _ in range(12):
        for r in range(5, 17):
            b = m.vram(r * 40 + 9, len(name))
            if bytes(b) and "".join(CM_INV.get(x, "") for x in b) == name:
                return
        m.press("FCTN", "X")
        m.frames(20)
    raise AssertionError("no " + name + " in the box")


if __name__ == "__main__":
    unittest.main()
