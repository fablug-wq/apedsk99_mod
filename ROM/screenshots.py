"""Screenshots of APEDSK TERMINAL in the emulator (F18A, co-simulated APEDSK99,
fake BBS) -> docs/screenshots/*.png.   TI99HEADLESS=... python3 ROM/screenshots.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_rom as tr                                     # noqa: E402

OUT = os.path.join(tr.REPO, "docs", "screenshots")
os.makedirs(OUT, exist_ok=True)
for f in os.listdir(OUT):
    if f.endswith(".png"):
        os.remove(os.path.join(OUT, f))


def shot(m, name):
    m.frames(30)
    m.screenshot(os.path.join(OUT, name))


def save(m):
    """from a field of the popup: the buttons, SAVE"""
    m.type("\rS")
    tr.wait_for(m, "In the list")


def choose(m, n):
    """the n-th entry of the list (from the first)"""
    for _ in range(12):
        m.press("FCTN", "E")
    for _ in range(n):
        m.press("FCTN", "X")


rig = tr.tc.Rig()
port, raw = str(tr.tc.BBS_PORT), str(tr.tc.RAW_PORT)
try:
    with tr.th.Machine(tr.ROM, disk="NONE", cards=[rig.card()], vdp="F18A") as m:
        m.menu(2)
        tr.wait_for(m, "BBS LIST", 300)
        # the list: 0 ANSI 40, 1 ANSI 64, 2 ANSI 80, 3 PETSCII, 4 Viewdata, then two examples
        for name, p, ch in (("Local test BBS", port, {}),
                            ("Local test 64", port, {tr.F_COLS: 1}),
                            ("Local test 80", port, {tr.F_COLS: 2}),
                            ("Local PETSCII", raw, {tr.F_TYPE: 1}),
                            ("Local Viewdata", port, {tr.F_TYPE: 2})):
            tr.popup(m, name=name, port=p, choices=ch)
            save(m)
        tr.popup(m, name="Retrocampus", host="bbs.retrocampus.com", port=6510, choices={tr.F_TYPE: 1})
        save(m)
        tr.popup(m, name="Retropoint", host="retro.example.net", port=2323, choices={tr.F_COLS: 2})
        save(m)
        m.type("S")
        tr.wait_for(m, "SAVE: DSK1.APENET")
        m.type("\r")
        tr.wait_for(m, "Saved")
        choose(m, 5)
        shot(m, "01-bbs-list.png")
        m.type("\r")
        tr.wait_for(m, "CONNECTION")
        shot(m, "02-popup.png")
        m.press("FCTN", "9")
        choose(m, 0)
        m.type("\r\r\r")
        tr.wait_for(m, "READY")
        m.type("Hello from the TI\r")
        tr.wait_for(m, "Hello from the TI")
        shot(m, "03-session-40.png")
        m.press("FCTN", "9")
        tr.wait_for(m, "D=DOWNLOAD")
        shot(m, "04-session-menu.png")
        m.press("FCTN", "9")
        m.type("XSEND\r")
        tr.tc.wait_line(m, "XSEND")
        m.press("FCTN", "9")
        tr.wait_for(m, "D=DOWNLOAD")
        m.type("D")
        tr.wait_for(m, "DSK1.")
        m.type("TEST\r")
        tr.wait_for(m, "Done.", 6000)
        shot(m, "05-download-done.png")
        m.type(" ")
        tr.hang_up(m)
        m.type("O")
        tr.wait_for(m, "OPTIONS")
        shot(m, "06-options.png")
        m.press("FCTN", "9")
        tr.wait_for(m, "BBS LIST")
        choose(m, 1)
        m.type("\r\r\r")
        tr.wait64(m, "READY")
        m.type("DEMO\r")
        tr.wait64(m, "Your choice")
        shot(m, "07-session-64.png")
        tr.hang_up(m, tr.wait64)
        choose(m, 2)
        m.type("\r\r\r")
        tr.wait80(m, "READY")
        m.type("DEMO\r")
        tr.wait80(m, "Your choice")
        shot(m, "08-session-80-colours.png")
        tr.hang_up(m, tr.wait80)
        choose(m, 3)
        m.type("\r\r\r")
        tr.wait_pet(m, "RAW READY")
        m.type("PETDEMO\r")
        tr.wait_pet(m, "YOUR CHOICE")
        shot(m, "09-petscii.png")
        tr.hang_up(m, lambda m, s: tr.wait_pet(m, s, 26))
        choose(m, 4)
        m.type("\r\r\r")
        tr.wait_vd(m, "READY")
        m.type("VDDEMO")
        m.press("CTRL", "M")
        tr.wait_vd(m, "Choice")
        shot(m, "10-viewdata.png")
    with tr.th.Machine(tr.ROM, disk="NONE", cards=[rig.card()]) as m:     # no F18A
        m.menu(2)
        tr.wait_for(m, "BBS LIST", 300)
        tr.call(m, port=raw, choices={tr.F_TYPE: 1})
        tr.wait_pet(m, "RAW READY", 24)
        m.type("PETDEMO\r")
        tr.wait_pet(m, "YOUR CHOICE", 24)
        shot(m, "11-petscii-9918.png")
        tr.hang_up(m, lambda m, s: tr.wait_pet(m, s, 24))
        tr.call(m, port=raw, choices={tr.F_TYPE: 1, tr.F_COLS: 1})      # 40x27
        tr.wait27(m, "RAW READY", pet=True)
        m.type("PETDEMO\r")
        tr.wait27(m, "YOUR CHOICE", pet=True)
        shot(m, "12-petscii-40x27.png")
        tr.hang_up(m, lambda m, s: tr.wait27(m, s, pet=True))
        tr.call(m, choices={tr.F_COLS: 2})                               # ANSI 40x27
        tr.wait27(m, "READY")
        m.type("ANSI\r")
        tr.wait27(m, "ANSI DONE")
        shot(m, "13-ansi-40x27.png")
        tr.hang_up(m, tr.wait27)
        tr.call(m, port=raw, choices={tr.F_TYPE: 1, tr.F_COLS: 2})      # PETSCII 40x25 COL
        tr.wait27(m, "RAW READY", pet=True)
        m.type("PETDEMO\r")
        tr.wait27(m, "YOUR CHOICE", pet=True)
        shot(m, "14-petscii-40x25-col.png")
        tr.hang_up(m, lambda m, s: tr.wait27(m, s, pet=True))
        tr.call(m, choices={tr.F_COLS: 3})                               # ANSI 40x25 COL
        tr.wait27(m, "READY")
        m.type("DEMO\r")
        tr.wait27(m, "Your choice")
        shot(m, "15-ansi-40x25-col.png")
finally:
    rig.close()
print("\n".join(sorted(os.listdir(OUT))))
