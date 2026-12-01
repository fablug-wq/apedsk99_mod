"""cmshots.py - screenshots of APEDSK COMMANDER on the emulated console (the
disk images of test_rom.py's commander tests) -> docs/screenshots/c*.png.

    XDT99=... TI99HEADLESS=... python3 ROM/cmshots.py
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_rom as tr                                                    # noqa: E402

OUT = os.path.join(tr.REPO, "docs", "screenshots")


def main():
    if not tr.cm_fixtures():
        sys.exit("xdt99 not found (XDT99)")
    for f in os.listdir(OUT):
        if f.startswith("c") and f.endswith(".png"):
            os.remove(os.path.join(OUT, f))
    rig = tr.tc.Rig()
    try:
        g = os.path.join(rig.sd, "GIOCHI")
        os.makedirs(g)
        for f in ("GAMES1.DSK", "TOOLS.DSK"):
            shutil.copy(os.path.join(tr.CM_DIR, f), g)
        os.makedirs(os.path.join(rig.sd, "ARCHIVIO"))
        shutil.copy(os.path.join(tr.CM_DIR, "BLANK.DSK"), rig.ftp)
        with tr.cm_patch(tr.power_on(tr.ROM, disk="NONE", cards=[rig.card()])) as m:
            def shot(name):
                m.frames(20)
                m.screenshot(os.path.join(OUT, name))
            m.menu(3)
            tr.wait_for(m, "COMMANDER IS LOADING", 300, step=1)
            m.frames(2)
            m.screenshot(os.path.join(OUT, "c00-loading.png"))
            tr.wait_for(m, "APEDSK COMMANDER", 600)
            m.frames(60)
            m.press("FCTN", "E")
            m.frames(20)
            m.type("\r")
            tr.cm_wait(m, "SD / ")
            shot("c01-root.png")
            tr.cm_cursor(m, "GIOCHI/")
            m.type("\r")
            tr.cm_wait(m, "GIOCHI/ ")
            tr.cm_cursor(m, "GAMES1")
            m.type("\r")
            tr.cm_wait(m, "? 1,2,3 disk")
            shot("c02-mount.png")
            m.type("2")
            tr.cm_wait(m, "2:GAMES1")
            m.press("FCTN", "D")
            m.frames(20)
            m.type(" ")
            m.type(" ")
            shot("c03-files.png")
            m.press("CTRL", "C")
            tr.cm_wait(m, "Copied:")
            m.press("FCTN", "1")
            tr.cm_wait(m, "DSK1 APEDSK1")
            m.press("CTRL", "V")
            tr.cm_yes(m, "Paste 2 files on DSK1? Y/N")
            tr.cm_wait(m, "Done.", 900)
            m.press("CTRL", "V")
            tr.cm_yes(m, "Paste 2 files on DSK1? Y/N")
            tr.cm_wait(m, "Overwrite?")
            shot("c04-overwrite.png")
            m.type("N")
            m.type("N")
            m.press("FCTN", "2")
            tr.cm_wait(m, "DSK2 TI-GAMES")
            m.frames(20)
            assert "Please wait" not in tr.cm_rows(m)[20], tr.cm_rows(m)[20]
            m.press("CTRL", "SPACE")                                   # PROG
            tr.cm_wait(m, "DSK2.PROG")
            shot("c05-basic.png")
            m.type("H")
            tr.cm_wait(m, "H-TXT")
            shot("c06-hex.png")
            m.press("FCTN", "9")
            tr.cm_wait(m, "APEDSK COMMANDER")
            m.press("FCTN", "I")
            tr.cm_wait(m, "Protected")
            shot("c07-info.png")
            m.press("FCTN", "9")
            tr.cm_wait(m, "APEDSK COMMANDER")
            m.press("FCTN", "S")
            m.frames(20)
            m.press("FCTN", "M")                                       # GAMES1
            tr.cm_wait(m, "To the folder:")
            tr.cm_pick(m, "ARCHIVIO/")
            shot("c08-move-to.png")
            m.press("ENTER")
            tr.cm_wait(m, "Move GAMES1 to ARCHIVIO? Y/N")
            shot("c12-confirm.png")
            m.type("Y")                                                # while it runs
            for _ in range(300):
                if " ok" in tr.cm_rows(m)[10]:
                    break
                m.frames(1)
            m.screenshot(os.path.join(OUT, "c09-move.png"))
            tr.cm_wait(m, "Done.", 2000)
            m.press("FCTN", "F")                                       # the filter
            m.type("T")
            tr.cm_wait(m, "Filter: T_")
            shot("c13-filter.png")
            m.press("FCTN", "9")
            m.frames(30)
            tr.cm_cursor(m, "TOOLS")
            m.press("FCTN", "H")
            m.type("A")
            m.type("3")
            tr.cm_wait(m, "GIOCHI/TOOLS")
            shot("c10-favourites.png")
            m.press("FCTN", "9")
            tr.cm_wait(m, "APEDSK COMMANDER")
            m.press("FCTN", "7")
            tr.cm_wait(m, "- keys")
            shot("c11-help.png")
            m.type(" ")
            tr.cm_wait(m, "AID Help")
            tr.cm_cursor(m, "TOOLS")
            m.press("FCTN", "A")                                       # the actions
            tr.cm_wait(m, "Action")
            m.press("FCTN", "X")
            shot("c14-action.png")
    finally:
        rig.close()
    print("\n".join(sorted(f for f in os.listdir(OUT) if f.startswith("c"))))


if __name__ == "__main__":
    main()
