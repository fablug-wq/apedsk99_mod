#!/usr/bin/env python3
"""Fake telnet BBS for the harness.

On connect it negotiates like a real BBS (WILL ECHO, WILL SGA, DO TTYPE, DO NAWS),
asks the terminal type, then sends an ANSI banner reporting what it understood.
Then it works in character mode, echoing what it receives. Lines:
  BIG   -> sends 5000 bytes of a known pattern (includes IAC escaped as IAC IAC)
  ANSI  -> an ANSI test page: cursor positioning, erase, colours, save/restore,
           a cursor position request (ESC[6n) whose answer it prints back
  KEYS  -> shows the code of every byte received (hex) until Q
  NOECHO -> says WONT ECHO and stops echoing: every line comes back as
           "GOT <hex bytes>" (CR, and LF if it follows), until the line ECHO
  COLORS -> inverse and colours (SGR 7 27 30-37 40-47 1 0), then COLORS DONE
  DEMO  -> a BBS main menu in ANSI colours and CP437 boxes (for screenshots)
  LINES -> 40 numbered lines, then LINES DONE (the screen scrolls)
  XSEND / XSEND1K -> XMODEM: sends TEST.TFI (a TIFILES PROGRAM file of 600
           bytes, every byte value), in blocks of 128 / 1024
  XSENDTXT -> XMODEM: sends 300 bytes of text (not a TI file)
  XRECV -> XMODEM: receives a file (CRC), keeps it as xrecv.bin in the current
           folder, says "XRECV OK <bytes>" (or "XRECV FAILED")
  YSEND -> YMODEM: sends BIG.TFI (TIFILES, 6 sectors) as big.tfi (block 0,
           blocks of 1024, the empty block 0 at the end), says "YSEND OK" (or "YSEND FAILED")
  YRECV -> YMODEM: receives a file, keeps it as yrecv.bin cut to the size of
           block 0, says "YRECV OK <name> <size>" (or "YRECV FAILED")
  PETSCII / PETDEMO -> a PETSCII test page / a PETSCII main menu (C64)
  VIEWDATA / VDDEMO -> a Viewdata (Prestel) test page / a Viewdata front page
  QUIT  -> says goodbye and closes the connection

With "raw" as third argument it is a plain TCP service instead (as POP3 or
SMTP would be): no telnet negotiation, no echo, "RAW READY", then lines come
back as "GOT <hex>"; QUIT closes, PETSCII PETDEMO VIEWDATA VDDEMO send their
pages (a PETSCII BBS is raw TCP: no telnet, the byte 255 is pi), XSEND and
XRECV are XMODEM without telnet.

usage: fake_bbs.py [port] [address] [raw]   (default 2323 on 127.0.0.1;
       use address 0.0.0.0 to reach it from the TI over the LAN)
"""
import re, socket, sys, time

IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240
ECHO, SGA, TTYPE, NAWS = 1, 3, 24, 31


def big_pattern():
    return bytes((i * 7) % 256 for i in range(5000))


def test_program():
    """TIFILES PROGRAM, 600 bytes: header, then 3 sectors (the last padded)"""
    data = bytes((i * 7 + 3) % 256 for i in range(600))
    hdr = bytes([7]) + b'TIFILES' + bytes([0, 3, 0x01, 0, 600 % 256, 0, 0, 0])
    return hdr.ljust(128, b'\0') + data.ljust(768, b'\0')


def test_program_big():
    """TIFILES PROGRAM, 1500 bytes: header, then 6 sectors (for blocks of 1024)"""
    data = bytes((i * 11 + 5) % 256 for i in range(1500))
    hdr = bytes([7]) + b'TIFILES' + bytes([0, 6, 0x01, 0, 1500 % 256, 0, 0, 0])
    return hdr.ljust(128, b'\0') + data.ljust(1536, b'\0')


TEXT_FILE = b''.join(b'LINE %02d OF A PLAIN FILE\r\n' % i for i in range(12))[:300]

SOH, STX, EOT, ACK, NAK, CAN = 1, 2, 4, 6, 0x15, 0x18


def crc16(data):
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


class TelnetIO:
    """bytes of a binary transfer over telnet: IAC IAC is 255, commands skipped;
    raw: plain TCP, every byte as it is"""
    def __init__(self, conn, raw=False):
        self.conn, self.buf, self.raw = conn, b'', raw

    def get(self, timeout):
        while True:
            if not self.buf:
                self.conn.settimeout(timeout)
                try:
                    chunk = self.conn.recv(1024)
                except socket.timeout:
                    return None
                if not chunk:
                    return None
                self.buf += chunk
            if self.buf[0] != IAC or self.raw:
                c, self.buf = self.buf[0], self.buf[1:]
                return c
            if len(self.buf) < 2:
                self.buf += self.conn.recv(1024)
                continue
            if self.buf[1] == IAC:
                self.buf = self.buf[2:]
                return IAC
            if self.buf[1] in (DO, DONT, WILL, WONT):
                while len(self.buf) < 3:
                    self.buf += self.conn.recv(1024)
                self.buf = self.buf[3:]
            else:
                self.buf = self.buf[2:]

    def read(self, n, timeout=5):
        out = b''
        while len(out) < n:
            c = self.get(timeout)
            if c is None:
                return None
            out += bytes([c])
        return out

    def send(self, data):
        data = bytes(data)
        self.conn.sendall(data if self.raw else data.replace(bytes([IAC]), bytes([IAC, IAC])))


def xsend(conn, data, use1k=False, raw=False):
    io = TelnetIO(conn, raw)
    while True:                                       # C (CRC) or NAK (checksum)
        c = io.get(60)
        if c is None:
            return False
        if c in (ord('C'), NAK):
            crc = c == ord('C')
            break
    blk, pos = 1, 0
    while pos < len(data):
        size = 1024 if use1k and crc else 128
        chunk = data[pos:pos + size].ljust(size, b'\x1a')
        pkt = bytes([STX if size == 1024 else SOH, blk & 255, 255 - (blk & 255)]) + chunk
        pkt += crc16(chunk).to_bytes(2, 'big') if crc else bytes([sum(chunk) & 255])
        for _ in range(10):
            io.send(pkt)
            r = None
            while r not in (ACK, NAK, CAN):
                r = io.get(10)
                if r is None:
                    break
            if r == ACK:
                break
            if r == CAN:
                return False
        else:
            return False
        pos += size
        blk += 1
    for _ in range(10):
        io.send([EOT])
        if io.get(10) == ACK:
            return True
    return False


def send_block(io, blk, chunk):
    """one block (CRC) until ACK -> True; False after 10 tries or CAN"""
    pkt = bytes([STX if len(chunk) == 1024 else SOH, blk & 255, 255 - (blk & 255)]) + chunk
    pkt += crc16(chunk).to_bytes(2, 'big')
    for _ in range(10):
        io.send(pkt)
        r = None
        while r not in (ACK, NAK, CAN):
            r = io.get(10)
            if r is None:
                break
        if r == ACK:
            return True
        if r == CAN:
            return False
    return False


def wait_c(io, timeout=60):
    while True:
        c = io.get(timeout)
        if c is None or c == CAN:
            return False
        if c == ord('C'):
            return True


def ysend(conn, data, name, raw=False):
    io = TelnetIO(conn, raw)
    if not wait_c(io):
        return False
    hdr = name.encode() + b'\0' + str(len(data)).encode() + b'\0'
    if not send_block(io, 0, hdr.ljust(128, b'\0')) or not wait_c(io, 10):
        return False
    blk, pos = 1, 0
    while pos < len(data):
        size = 1024 if len(data) - pos > 128 else 128
        if not send_block(io, blk, data[pos:pos + size].ljust(size, b'\x1a')):
            return False
        pos += size
        blk += 1
    for _ in range(10):
        io.send([EOT])
        if io.get(10) == ACK:
            break
    else:
        return False
    return wait_c(io, 10) and send_block(io, 0, bytes(128))


def yrecv(conn, raw=False):
    """-> (name, size, data cut to size) or None"""
    io = TelnetIO(conn, raw)
    for _ in range(20):
        io.send(b'C')
        c = io.get(3)
        if c == SOH:
            break
    else:
        return None
    body = io.read(2 + 128 + 2)
    if body is None or body[0] != 0 or crc16(body[2:130]) != int.from_bytes(body[130:], 'big'):
        return None
    name, rest = body[2:130].split(b'\0', 1)
    size = int(rest.split(b'\0', 1)[0].split(b' ')[0] or b'0')
    io.send([ACK])
    data = xrecv(conn, raw, io)
    if data is None:
        return None
    for _ in range(5):                                # C: the empty block 0
        io.send(b'C')
        c = io.get(3)
        if c == SOH:
            body = io.read(2 + 128 + 2)
            if body is not None and body[0] == 0 and not any(body[2:130]):
                io.send([ACK])
                return name.decode('latin-1'), size, data[:size]
            return None
    return None


def xrecv(conn, raw=False, io=None):
    io = io or TelnetIO(conn, raw)
    for _ in range(20):
        io.send(b'C')
        c = io.get(3)
        if c in (SOH, STX):
            break
    else:
        return None
    data, blk = b'', 1
    while True:
        if c == EOT:
            io.send([ACK])
            return data
        if c == CAN:
            return None
        if c in (SOH, STX):
            size = 1024 if c == STX else 128
            body = io.read(2 + size + 2)
            if body is None:
                return None
            n, inv, chunk, crc = body[0], body[1], body[2:2 + size], body[2 + size:]
            if n + inv == 255 and crc16(chunk) == int.from_bytes(crc, 'big'):
                if n == blk & 255:
                    data += chunk
                    blk += 1
                io.send([ACK])
            else:
                io.send([NAK])
        c = io.get(10)
        if c is None:
            return None


def lines_back(conn, stop):
    """every line received -> GOT <hex of its bytes, CR and a following LF included>"""
    conn.settimeout(30)
    line, pending = b'', b''
    while True:
        c, pending = (pending, b'') if pending else (conn.recv(1), b'')
        if not c:
            return False
        line += c
        if c == b'\r':
            conn.settimeout(0.3)
            try:
                nxt = conn.recv(1)
                if nxt == b'\n':
                    line += nxt
                else:
                    pending = nxt                     # the start of the next line
            except socket.timeout:
                pass
            conn.settimeout(30)
            text = line.strip(b'\r\n\x00')
            conn.sendall(b'GOT ' + b' '.join(b'%02X' % x for x in line) + b'\r\n')
            if text.upper() == stop:
                return True
            line = b''


PAGES = {}


def handle_raw(conn):
    conn.sendall(b'RAW READY\r\n')
    conn.settimeout(30)
    line = b''
    while True:
        try:
            c = conn.recv(1)
        except socket.timeout:
            return
        if not c:
            return
        if c == b'\n' and not line:
            continue
        line += c
        if c != b'\r':
            continue
        conn.settimeout(0.3)                          # CR LF: the LF is part of the line
        try:
            nxt = conn.recv(1)
            if nxt == b'\n':
                line += nxt
        except socket.timeout:
            pass
        conn.settimeout(30)
        text = line.strip(b'\r\n\x00').upper()
        if text in PAGES:
            conn.sendall(PAGES[text]())
        elif text == b'XSEND':
            ok = xsend(conn, test_program(), raw=True)
            conn.sendall(b'\r\nXSEND %s\r\n' % (b'OK' if ok else b'FAILED'))
        elif text == b'XRECV':
            data = xrecv(conn, raw=True)
            if data is not None:
                with open('xrecv.bin', 'wb') as out:
                    out.write(data)
            conn.sendall(b'\r\nXRECV %s\r\n' % (b'OK %d' % len(data) if data is not None else b'FAILED'))
        else:
            conn.sendall(b'GOT ' + b' '.join(b'%02X' % x for x in line) + b'\r\n')
            if text == b'QUIT':
                return
        line = b''


# --- PETSCII (Commodore 64): codes as received by a C64
P_CLR, P_HOME, P_RVS, P_RVOFF, P_LOWER, P_UPPER = 147, 19, 18, 146, 14, 142
P_DOWN, P_UP, P_RIGHT, P_LEFT, P_DEL, P_INST = 17, 145, 29, 157, 20, 148
P_COL = {'black': 144, 'white': 5, 'red': 28, 'cyan': 159, 'purple': 156, 'green': 30,
         'blue': 31, 'yellow': 158, 'orange': 129, 'brown': 149, 'lred': 150, 'dgrey': 151,
         'grey': 152, 'lgreen': 153, 'lblue': 154, 'lgrey': 155}


def pet_text(s):
    """ASCII -> PETSCII in the upper-case set (letters 65-90)"""
    return bytes(ord(c.upper()) for c in s)


def petscii_page():
    """codes that the test checks, then PETSCII DONE"""
    out = bytes([P_CLR, P_COL['white']]) + pet_text('PETSCII TEST') + b'\r'
    out += bytes([P_COL['red']]) + b'R' + bytes([P_COL['green']]) + b'G' + \
        bytes([P_COL['blue']]) + b'B' + bytes([P_COL['lgrey']]) + b'\r'          # row 1
    out += bytes([P_RVS]) + pet_text('REV') + bytes([P_RVOFF]) + b'N\r'          # row 2
    out += bytes([176, 192, 174, 32, 255, 32, 166]) + b'\r'                    # row 3
    out += pet_text('ABCDEFGH') + bytes([P_LEFT, P_LEFT, P_LEFT, P_DEL]) + b'\r'  # row 4: ABCDFGH
    out += pet_text('XY') + bytes([P_LEFT, P_INST]) + b'Z\r'                   # row 5: XZY
    out += bytes([P_HOME, P_DOWN, P_DOWN, P_DOWN, P_DOWN, P_DOWN, P_DOWN]) + \
        bytes([P_RIGHT] * 5) + b'*' + bytes([P_UP]) + b'^' + b'\r'              # (6,5) *, (5,6) ^
    out += b'\r' + pet_text('PETSCII DONE') + b'\r'                            # row 7
    return out


def petscii_lower():
    """the lower-case set: unshifted letters are lower case, shifted capitals"""
    return bytes([P_LOWER]) + pet_text('ab') + bytes([193, 194]) + b'\r' + pet_text('LOWER DONE') + b'\r'


def petscii_demo():
    """a BBS main menu: a logo of reverse spaces, boxes with titles, the keys
    in reverse (an original screen in the style of the C64 BBSes)"""
    C = P_COL
    o = bytearray([P_CLR, P_UPPER])
    logo = ["### ### ###     ### ### ###",
            "# # # # #       # # # # #  ",
            "### ### ##  ### ##  ##  ###",
            "# # #   #       # # # #   #",
            "# # #   ###     ### ### ###"]
    colours = [C['lblue'], C['lblue'], C['cyan'], C['cyan'], C['lgreen']]
    for row, col in zip(logo, colours):
        o += bytes([col, 32, 32])
        rev = False
        for ch in row:
            if (ch == '#') != rev:
                rev = ch == '#'
                o += bytes([P_RVS if rev else P_RVOFF])
            o.append(32)
        o += bytes([P_RVOFF, 13])
    o += bytes([C['grey']]) + pet_text('  TI-99/4A  APEDSK99  PETSCII') + b'\r\r'

    def box(title, items, colour):
        b = bytearray([colour, 176]) + bytes([192] * 2) + pet_text(title) + bytes([192] * (33 - len(title))) + bytes([174, 13])
        for key, text in items:
            b += bytes([125, 32, C['yellow'], P_RVS]) + pet_text(key) + bytes([P_RVOFF, C['white'], 32]) + \
                pet_text(text.ljust(32)) + bytes([colour, 125, 13])
        b += bytes([173]) + bytes([192] * 35) + bytes([189, 13])
        return b
    o += box('NEWS', [('1', 'Retro computing news'), ('2', 'Italian news')], C['purple'])
    o += box('NET', [('C', 'Chat'), ('M', 'Messages'), ('F', 'Files (XMODEM)')], C['grey'])
    o += box('MISC', [('A', 'About this BBS'), ('G', 'Gallery')], C['brown'])
    o += bytes([C['lblue']]) + pet_text(' .=EXIT     YOUR CHOICE: ')
    return bytes(o)


# --- Viewdata (Prestel): 40 x 24, attributes as ESC + letter
V_ESC, V_CLS, V_HOME, V_CR, V_LF = 27, 12, 30, 13, 10


def va(letter):
    return bytes([V_ESC, ord(letter)])


def viewdata_page():
    o = bytes([V_CLS]) + b'VIEWDATA TEST\r\n'                              # row 0
    o += va('A') + b'RED\r\n'                                             # row 1
    o += va('W') + bytes([0x7F, 0x21]) + b'A' + bytes([0x35]) + b'\r\n'    # row 2: mosaics, A blasts through
    o += va('W') + va('Z') + bytes([0x7F]) + va('Y') + bytes([0x7F]) + b'\r\n'   # row 3: separated, contiguous
    o += va('D') + va(']') + va('G') + b'BG\r\n'                           # row 4: on blue
    o += b'#_[{\r\n'                                                       # row 5: national characters
    o += va('X') + b'SECRET' + va('G') + b'OK\r\n'                         # row 6: conceal
    o += va('W') + bytes([0x7F]) + va('^') + va('A') + va('B') + b'\r\n'   # row 7: hold
    o += bytes([0x81]) + b'C1\r\n'                                         # row 8: an 8-bit attribute
    o += va('H') + b'FLASH' + va('I') + b'STEADY\r\n'                       # row 9: flash, steady
    o += bytes([V_HOME]) + bytes([V_LF] * 10) + bytes([9] * 3) + b'X'      # (10, 3)
    o += bytes([8, 8]) + b'Y'                                              # (10, 2): overwrites
    o += bytes([V_HOME, 11]) + b'Z'                                        # up from row 0: row 23
    o += bytes([V_HOME]) + bytes([V_LF] * 12) + b'VIEWDATA DONE'
    return o


def viewdata_demo():
    """a front page: a mosaic band, the title, a coloured menu of numbers"""
    o = bytearray([V_CLS])
    band = va('T') + va(']') + va('W') + bytes([0x2C] * 36)               # blue band, white mosaics
    o += band + b'\r\n'
    o += va('T') + va(']') + va('M') + va('C') + b'  APEDSK VIEWDATA   ' + va('G') + b'  ' + b'1p\r\n'
    o += band + b'\r\n\r\n'
    items = [('1', 'News', 'C'), ('2', 'Weather', 'B'), ('3', 'Retro computing', 'F'),
             ('4', 'Messages', 'E'), ('5', 'Games', 'A'), ('9', 'About', 'G')]
    for key, text, col in items:
        o += b' ' + va('C') + key.encode() + b' ' + va(col) + text.encode() + b'\r\n'
    o += b'\r\n' + va('Q') + bytes([0x7F] * 6) + va('R') + bytes([0x7F] * 6) + \
        va('T') + bytes([0x7F] * 6) + va('V') + bytes([0x7F] * 6) + b'\r\n'
    o += b'\r\n' + va('F') + b'Choice, then _   *0 back' + b'\r\n'
    return bytes(o)


def petscii_big():
    """30 lines: the screen scrolls"""
    return b''.join(pet_text('LINE %02d' % i) + b'\r' for i in range(30)) + pet_text('BIG DONE') + b'\r'


PAGES.update({b'PETBIG': petscii_big, b'PETSCII': petscii_page, b'PETLOWER': petscii_lower, b'PETDEMO': petscii_demo,
              b'VIEWDATA': viewdata_page, b'VDDEMO': viewdata_demo})


def handle(conn):
    conn.settimeout(3)
    conn.sendall(bytes([IAC, WILL, ECHO, IAC, WILL, SGA, IAC, DO, TTYPE, IAC, DO, NAWS]))
    ttype, naws, opts, data = None, None, [], b''
    buf = b''
    deadline = time.time() + 3
    def answered(opt, value):                       # WONT, or WILL and then the value
        return value is not None or (WONT, opt) in opts
    while time.time() < deadline and not (answered(TTYPE, ttype) and answered(NAWS, naws)):
        try:
            chunk = conn.recv(256)
        except socket.timeout:
            break
        if not chunk:
            return
        buf += chunk
        while True:                                   # parse what we have
            i = buf.find(bytes([IAC]))
            if i < 0 or i + 1 >= len(buf):
                break
            cmd = buf[i + 1]
            if cmd in (DO, DONT, WILL, WONT):
                if i + 2 >= len(buf):
                    break
                opt = buf[i + 2]
                opts.append((cmd, opt))
                if cmd == WILL and opt == TTYPE:
                    conn.sendall(bytes([IAC, SB, TTYPE, 1, IAC, SE]))     # SEND
                buf = buf[i + 3:]
            elif cmd == SB:
                j = buf.find(bytes([IAC, SE]), i)
                if j < 0:
                    break
                sub = buf[i + 2:j]
                if sub[0] == TTYPE and sub[1] == 0:
                    ttype = sub[2:].decode('ascii', 'replace')
                elif sub[0] == NAWS and len(sub) == 5:
                    naws = (sub[1] * 256 + sub[2], sub[3] * 256 + sub[4])
                buf = buf[j + 2:]
            else:
                buf = buf[i + 2:]
    names = {DO: 'DO', DONT: 'DONT', WILL: 'WILL', WONT: 'WONT'}
    nego = ' '.join('%s-%d' % (names[c], o) for c, o in opts)
    cols = '%dx%d' % naws if naws else 'none'
    banner = ('\x1b[2J\x1b[1;1H\x1b[1;33mFAKE BBS\x1b[0m\r\n'
              'NEGO %s\r\nTTYPE %s\r\nNAWS %s\r\n' % (nego, ttype, cols)).encode()
    banner += bytes([0xC9, 0xCD, 0xCD, 0xBB]) + b'\r\n'          # CP437 box corner + lines
    banner += b'IAC>' + bytes([IAC, IAC]) + b'<\r\n'               # a real 0xFF data byte
    banner += b'READY\r\n'
    conn.sendall(banner)
    print('fake_bbs: nego=%r ttype=%r naws=%r' % (nego, ttype, cols), flush=True)

    conn.settimeout(30)
    line = b''
    while True:
        try:
            chunk = conn.recv(256)
        except socket.timeout:
            return
        if not chunk:
            return
        chunk = re.sub(rb'\xff[\xfb-\xfe].', b'', chunk)  # option answers are not text
        conn.sendall(chunk.replace(b'\r', b'\r\n'))  # echo (we said WILL ECHO)
        line += chunk
        while b'\r' in line:
            cmd, line = line.split(b'\r', 1)
            cmd = cmd.strip().upper()
            if cmd == b'BIG':
                conn.sendall(big_pattern().replace(bytes([IAC]), bytes([IAC, IAC])) + b'END\r\n')
            elif cmd == b'ANSI':
                ansi_page(conn)
            elif cmd == b'KEYS':
                keys(conn)
            elif cmd == b'NOECHO':
                conn.sendall(bytes([IAC, WONT, ECHO]) + b'NOECHO ON\r\n')
                if not lines_back(conn, b'ECHO'):
                    return
                conn.sendall(bytes([IAC, WILL, ECHO]) + b'ECHO ON\r\n')
                line = b''
                conn.settimeout(30)
            elif cmd == b'COLORS':
                E = '\x1b['
                conn.sendall((E + '2J' + E + 'H' + 'COLORS' + '\r\n' +
                              'a' + E + '7m' + 'Hi A1.' + E + '27m' + 'b' + '\r\n' +
                              E + '31m' + 'R' + E + '1;32m' + 'G' + E + '0m' + 'N' + '\r\n' +
                              E + '44;33m' + 'Y' + E + '7m' + 'V' + E + '0m' + '\r\n' +
                              'COLORS DONE\r\n').encode())
            elif cmd == b'DEMO':
                conn.sendall(demo_screen())
            elif cmd == b'LINES':
                conn.sendall(b''.join(b'LINE %02d\r\n' % i for i in range(40)) + b'LINES DONE\r\n')
            elif cmd in (b'VIEWDATA', b'VDDEMO'):
                conn.sendall(PAGES[cmd]().replace(bytes([IAC]), bytes([IAC, IAC])))
            elif cmd in (b'XSEND', b'XSEND1K', b'XSENDTXT'):
                data = TEXT_FILE if cmd == b'XSENDTXT' else test_program()
                ok = xsend(conn, data, cmd == b'XSEND1K')
                conn.sendall(b'\r\nXSEND %s\r\n' % (b'OK' if ok else b'FAILED'))
                line = b''
                conn.settimeout(30)
            elif cmd == b'YSEND':
                ok = ysend(conn, test_program_big(), 'big.tfi')
                conn.sendall(b'\r\nYSEND %s\r\n' % (b'OK' if ok else b'FAILED'))
                line = b''
                conn.settimeout(30)
            elif cmd == b'YRECV':
                got = yrecv(conn)
                if got is not None:
                    with open('yrecv.bin', 'wb') as f:
                        f.write(got[2])
                conn.sendall(b'\r\nYRECV %s\r\n' % (('OK %s %d' % got[:2]).encode() if got else b'FAILED'))
                line = b''
                conn.settimeout(30)
            elif cmd == b'XRECV':
                data = xrecv(conn)
                if data is not None:
                    with open('xrecv.bin', 'wb') as f:
                        f.write(data)
                conn.sendall(b'\r\nXRECV %s\r\n' % (b'OK %d' % len(data) if data is not None else b'FAILED'))
                line = b''
                conn.settimeout(30)
            elif cmd == b'QUIT':
                conn.sendall(b'Bye\r\n')
                return


def read_until(conn, end, limit=64):
    data = b''
    while not data.endswith(end) and len(data) < limit:
        chunk = conn.recv(1)
        if not chunk:
            break
        data += chunk
    return data


def ansi_page(conn):
    E = '\x1b['
    conn.sendall((E + '2J' + E + 'H' + 'ANSI TEST' +
                  E + '5;10H' + 'XX' +
                  E + '10;1H' + 'LINEA DA TAGLIARE' + E + '10;6H' + E + 'K' +
                  E + '3;30H' + E + '1;31m' + 'ROSSO' + E + '0m' +
                  E + '?25l' + E + '12;3H' + E + '6n').encode())
    cpr = read_until(conn, b'R')
    conn.sendall((E + '14;1H' + 'CPR ' + cpr.decode('ascii', 'replace').replace('\x1b', '^') +
                  E + 's' + E + '20;20H' + 'Z' + E + 'u' + 'U' +
                  E + '16;1H').encode() +
                 bytes([0xC9, 0xCD, 0xCD, 0xCD, 0xBB]) + b'\r\n' +
                 bytes([0xC8, 0xCD, 0xCD, 0xCD, 0xBC]) + b'\r\nANSI DONE\r\n')


def demo_screen():
    E = '\x1b['
    out = E + '0m' + E + '2J' + E + 'H'
    out += E + '1;37;44m' + ' THE FAKE BBS '.center(78) + E + '0m\r\n\r\n'
    w = 44
    out += E + '1;36m' + '\xc9' + '\xcd' * w + '\xbb\r\n'
    items = [('F', 'File areas', 'TI-99/4A, TIFILES'),
             ('M', 'Message boards', '12 new messages'),
             ('C', 'Chat with the sysop', 'online'),
             ('X', 'XMODEM test files', 'XSEND, XRECV'),
             ('G', 'Goodbye', '')]
    for key, name, note in items:
        line = (E + '1;36m\xba ' + E + '1;33m[' + E + '1;37m' + key + E + '1;33m] ' +
                E + '0;32m' + name.ljust(20) + E + '0;35m' + note.ljust(w - 25) + E + '1;36m\xba\r\n')
        out += line
    out += '\xc8' + '\xcd' * w + '\xbc' + E + '0m\r\n\r\n'
    out += E + '7m Time left: 59 min ' + E + '0m  ' + E + '31mRed ' + E + '32mGreen ' + E + '33mYellow ' + \
        E + '34mBlue ' + E + '35mMagenta ' + E + '36mCyan ' + E + '1;37mWhite' + E + '0m\r\n\r\n'
    out += E + '1;32mYour choice: ' + E + '0m'
    return out.encode('latin-1')


def keys(conn):
    conn.sendall(b'KEYS: Q per finire\r\n')
    while True:
        c = conn.recv(1)
        if not c or c == b'Q':
            break
        conn.sendall(b'%02X ' % c[0])
    conn.sendall(b'\r\nKEYS DONE\r\n')


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 2323
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    addr = sys.argv[2] if len(sys.argv) > 2 else '127.0.0.1'
    raw = len(sys.argv) > 3 and sys.argv[3] == 'raw'
    s.bind((addr, port))
    s.listen(1)
    print('fake_bbs: listening on %s:%d' % (addr, port), flush=True)
    while True:
        conn, _ = s.accept()
        try:
            handle_raw(conn) if raw else handle(conn)
        except OSError as e:
            print('fake_bbs:', e, flush=True)
        conn.close()


if __name__ == '__main__':
    main()
