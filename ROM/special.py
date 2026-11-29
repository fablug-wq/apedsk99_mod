#!/usr/bin/env python3
"""Generates special.a99's data, special_font.a99: the glyphs that PETSCII and
Viewdata need and the TI font has not.

The letters, digits and punctuation of both come at run time from the menus'
font (the console GROM and font.py), so they look like the rest of the
terminal. Here, drawn for the 6 x 8 cell of text mode (the VDP shows the 6
leftmost bits of each byte):

  PGFX  the 64 graphic characters of the Commodore 64's upper-case set
        (screen codes 64-127), then up and left arrows (screen codes 30, 31),
        then the 4 that differ in the lower-case set (94, 95, 105, 122).
        Drawn here for 6 pixels, not copied from the Commodore character ROM:
        lines, corners, blocks, quarters, checkerboards and card suits.
  VGLY  Viewdata: left, right and up arrows, three quarters, double bar,
        dash (the mosaics are computed by the code)

usage: python3 special.py > special_font.a99
"""

def g(*rows):
    rows = (list(rows) + [""] * 8)[:8]
    out = []
    for r in rows:
        b = 0
        for i, ch in enumerate(r.ljust(6)[:6]):
            if ch == "#":
                b |= 0x80 >> i
        out.append(b)
    return out


def hline(y):
    return g(*["######" if i == y else "" for i in range(8)])


def vline(x, w=1):
    return g(*[" " * x + "#" * w] * 8)


def rows_on(ys, cols="######"):
    return g(*[cols if i in ys else "" for i in range(8)])


FULL = "######"
LEFT, RIGHT = "###", "   ###"
CHECK = [g(*["# # # " if i % 2 == 0 else " # # #" for i in range(8)])]

PGFX = [
    hline(3),                                                   # 64
    g("  #", " ###", "#####", "#####", "# # #", "  #", " ###"),     # 65 spade
    vline(2),                                                   # 66
    hline(3),                                                   # 67
    hline(2),                                                   # 68
    hline(1),                                                   # 69
    hline(5),                                                   # 70
    vline(1),                                                   # 71
    vline(4),                                                   # 72
    g("", "", "", "###", "   #", "    #", "    #", "    #"),     # 73 arc top right
    g("#", "#", "#", " #", "  ###"),                            # 74 arc bottom left
    g("    #", "    #", "    #", "   #", "###"),                # 75 arc bottom right
    g("#", "#", "#", "#", "#", "#", "#", "######"),             # 76 corner low left
    g("#", " #", "  #", "  #", "   #", "   #", "    #", "     #"),   # 77 \
    g("     #", "    #", "   #", "   #", "  #", "  #", " #", "#"),   # 78 /
    g("######", "#", "#", "#", "#", "#", "#", "#"),             # 79 corner top left
    g("######", "     #", "     #", "     #", "     #", "     #", "     #", "     #"),  # 80
    g("", " ###", "#####", "#####", "#####", " ###"),           # 81 ball
    hline(6),                                                   # 82
    g("", " # #", "#####", "#####", " ###", "  #"),             # 83 heart
    vline(0),                                                   # 84
    g("", "", "", "  ###", " #", "#", "#", "#"),                # 85 arc top left
    g("#    #", " #  #", "  ##", "  ##", " #  #", "#    #", "#    #"),     # 86 x
    g("", " ###", "#   #", "#   #", "#   #", " ###"),           # 87 circle
    g("  #", " ###", "  #", "## ##", "## ##", "  #", " ###"),   # 88 club
    vline(5),                                                   # 89
    g("  #", " ###", "#####", "#####", " ###", "  #"),          # 90 diamond
    g("  #", "  #", "  #", "######", "  #", "  #", "  #", "  #"),   # 91 cross
    g(*["# #" if i % 2 == 0 else " # " for i in range(8)]),     # 92 checkerboard, left half
    vline(2),                                                   # 93
    g("", "", "######", " #  #", " #  #", " #  #", " #  #"),    # 94 pi
    g("######", " #####", "  ####", "   ###", "    ##", "     #"),     # 95 triangle top right
    g(),                                                        # 96 blank
    g(*[LEFT] * 8),                                             # 97 left half
    rows_on(range(4, 8)),                                       # 98 lower half
    hline(0),                                                   # 99 top line
    hline(7),                                                   # 100 bottom line
    vline(0),                                                   # 101 left line
    CHECK[0],                                                   # 102 checkerboard
    vline(5),                                                   # 103 right line
    g("", "", "", "", "# # # ", " # # #", "# # # ", " # # #"),  # 104 checkerboard, lower half
    g("######", "##### ", "####  ", "###   ", "##    ", "#     "),    # 105 triangle top left
    vline(4, 2),                                                # 106 right quarter
    g("  #", "  #", "  #", "  ####", "  #", "  #", "  #", "  #"),   # 107 tee right
    g("", "", "", "", RIGHT, RIGHT, RIGHT, RIGHT),              # 108 quadrant low right
    g("  #", "  #", "  #", "  ####"),                           # 109 corner bottom left
    g("", "", "", "###", "  #", "  #", "  #", "  #"),           # 110 corner top right
    rows_on((6, 7)),                                            # 111 lower quarter
    g("", "", "", "  ####", "  #", "  #", "  #", "  #"),        # 112 corner top left
    g("  #", "  #", "  #", "######"),                           # 113 tee up
    g("", "", "", "######", "  #", "  #", "  #", "  #"),        # 114 tee down
    g("  #", "  #", "  #", "###", "  #", "  #", "  #", "  #"),  # 115 tee left
    vline(0, 2),                                                # 116 left quarter
    vline(0, 3),                                                # 117 left three eighths
    vline(3, 3),                                                # 118 right three eighths
    rows_on((0, 1)),                                            # 119 upper quarter
    rows_on((0, 1, 2)),                                         # 120 upper three eighths
    rows_on((5, 6, 7)),                                         # 121 lower three eighths
    g("     #", "     #", "     #", "     #", "     #", "     #", "     #", "######"),  # 122
    g("", "", "", "", LEFT, LEFT, LEFT, LEFT),                  # 123 quadrant low left
    g(RIGHT, RIGHT, RIGHT, RIGHT),                              # 124 quadrant up right
    g("  #", "  #", "  #", "###"),                              # 125 corner bottom right
    g(LEFT, LEFT, LEFT, LEFT),                                  # 126 quadrant up left
    g(LEFT, LEFT, LEFT, LEFT, RIGHT, RIGHT, RIGHT, RIGHT),      # 127 quadrants diagonal
    # screen codes 30, 31: up arrow, left arrow
    g("  #", " ###", "# # #", "  #", "  #", "  #", "  #"),
    g("", "  #", " #", "######", " #", "  #"),
    # the lower-case set: 94, 95, 105, 122
    g(*[" # # #" if i % 2 == 0 else "# # # " for i in range(8)]),   # 94 checkerboard, other phase
    g("#  #  ", " #  # ", "  #  #", "#  #  ", " #  # ", "  #  #", "#  #  ", " #  # "),  # 95 hatch
    g("  #  #", " #  # ", "#  #  ", "  #  #", " #  # ", "#  #  ", "  #  #", " #  # "),  # 105 hatch
    g("", "     #", "    #", "#  #", " ##", "  #"),             # 122 check mark
]
assert len(PGFX) == 70, len(PGFX)

VGLY = [
    g("", "  #", " #", "######", " #", "  #"),                 # 0 left arrow
    g("", "   #", "    #", "######", "    #", "   #"),         # 1 right arrow
    g("  #", " ###", "# # #", "  #", "  #", "  #", "  #"),      # 2 up arrow
    g("##", " #", "##  #", "# ##", "  ##", " # #", "#  ##", "   #"),   # 3 three quarters
    g(" # #", " # #", " # #", " # #", " # #", " # #", " # #"),  # 4 double bar
    g("", "", "", "#####"),                                    # 5 dash
]


def emit(name, glyphs):
    print(name)
    for gl in glyphs:
        print("       BYTE " + ",".join(">%02X" % b for b in gl))


if __name__ == "__main__":
    print("* special_font.a99 - generated by special.py: PETSCII and Viewdata glyphs")
    emit("PGFX", PGFX)
    emit("VGLY", VGLY)
    print("       EVEN")
