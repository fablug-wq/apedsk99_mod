#!/usr/bin/env python3
"""
TI AI BRIDGE - telnet bridge to Google Gemini for APEDSK TERMINAL (TI-99/4A)

The TI connects over telnet as it would to a BBS; the script forwards the
questions to Gemini (HTTPS) and sends the answers back as ASCII, wrapped
for 40/64/80 columns, pausing at the end of each screen. On connection it
asks for the columns and the format:
  text = upper-case underlined headings, indented lists
  ANSI = the same, with headings and bold in inverse video (ESC[7m)

Python standard library only (3.8+). Settings in ti_ai_bridge.ini in the
same folder.

Usage:
    python ti_ai_bridge.py            # normal
    python ti_ai_bridge.py --fake     # canned answers, Gemini not used
"""

import argparse
import asyncio
import configparser
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request

IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240

API_URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
           "{model}:streamGenerateContent?alt=sse")

# internal style markers (zero width, converted on output)
B_ON, B_OFF, H_ON, H_OFF = "\x01", "\x02", "\x03", "\x04"
MARKERS = B_ON + B_OFF + H_ON + H_OFF
ANSI_ON, ANSI_OFF = "\x1b[7m", "\x1b[0m"

# ------------------------------------------------------------ UI strings
TEXT = {
    "it": {
        "title": "TI AI BRIDGE - GEMINI",
        "cols": "Colonne? 4=40 6=64 8=80 (Enter=40): ",
        "fmt": "Formato? 1=testo 2=ANSI (Enter={0}): ",
        "fmt_names": {"plain": "testo", "ansi": "ANSI"},
        "help": "Scrivi e premi Enter.\n/N nuova chat  /Q esci  /H aiuto",
        "new": "Nuova chat.",
        "bye": "Ciao!",
        "wait": "...",
        "more": "-- ALTRO: un tasto --",
        "switch": "[{0} non disponibile, passo a {1}]",
        "err": "[ERRORE] {0}",
        "nokey": "Manca la chiave API in ti_ai_bridge.ini",
    },
    "en": {
        "title": "TI AI BRIDGE - GEMINI",
        "cols": "Columns? 4=40 6=64 8=80 (Enter=40): ",
        "fmt": "Format? 1=text 2=ANSI (Enter={0}): ",
        "fmt_names": {"plain": "text", "ansi": "ANSI"},
        "help": "Type and press Enter.\n/N new chat  /Q quit  /H help",
        "new": "New chat.",
        "bye": "Bye!",
        "wait": "...",
        "more": "-- MORE: press a key --",
        "switch": "[{0} unavailable, switching to {1}]",
        "err": "[ERROR] {0}",
        "nokey": "API key missing in ti_ai_bridge.ini",
    },
}

DEFAULT_SYSTEM = (
    "You are chatting through a vintage TI-99/4A home computer terminal "
    "with a small text screen. Reply in the same language as the user. "
    "You may use only light markdown: '#' for a short heading, '**' for "
    "bold, '-' or '1.' for lists. No tables, no code blocks, no links, "
    "no emoji. Keep answers short (at most about 120 words) unless the "
    "user explicitly asks for more."
)


# ---------------------------------------------------------------- config
def load_config(path):
    cp = configparser.ConfigParser()
    cp.read(path, encoding="utf-8")
    g = lambda s, k, d: cp.get(s, k, fallback=d).strip()
    cfg = {
        "api_key": os.environ.get("GEMINI_API_KEY") or g("gemini", "api_key", ""),
        "models": [m.strip() for m in
                   g("gemini", "models",
                     "gemini-flash-latest, gemini-flash-lite-latest").split(",")
                   if m.strip()],
        "system": g("gemini", "system_prompt", "") or DEFAULT_SYSTEM,
        "host": g("server", "host", "0.0.0.0"),
        "port": int(g("server", "port", "2323")),
        "echo": g("server", "echo", "yes").lower() in ("yes", "si", "1", "true"),
        "lang": g("server", "language", "en").lower(),
        "rows": int(g("server", "rows", "24")),
        "format": g("server", "format", "plain").lower(),
        "history": int(g("chat", "history_turns", "6")),
    }
    if cfg["lang"] not in TEXT:
        cfg["lang"] = "en"
    if cfg["format"] not in ("plain", "ansi"):
        cfg["format"] = "plain"
    return cfg


# ------------------------------------------------ text cleanup for the TI
ACCENTS = {
    "à": "a'", "á": "a'", "è": "e'", "é": "e'", "ì": "i'", "í": "i'",
    "ò": "o'", "ó": "o'", "ù": "u'", "ú": "u'",
    "À": "A'", "Á": "A'", "È": "E'", "É": "E'", "Ì": "I'", "Í": "I'",
    "Ò": "O'", "Ó": "O'", "Ù": "U'", "Ú": "U'",
    "“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
    "‘": "'", "’": "'", "‚": "'",
    "–": "-", "—": "-", "‒": "-", "−": "-", "…": "...", "•": "-",
    "·": "-", " ": " ", "\t": "  ", "×": "x", "€": "EUR",
    "°": " deg ", "ß": "ss", "æ": "ae", "Æ": "AE", "ø": "o", "Ø": "O",
}


def to_ascii(s):
    out = []
    for ch in s:
        if ch in ACCENTS:
            out.append(ACCENTS[ch])
        elif ch == "\n" or ch in MARKERS or 32 <= ord(ch) < 127:
            out.append(ch)
        else:
            base = unicodedata.normalize("NFKD", ch)
            out.append("".join(c for c in base if 32 <= ord(c) < 127))
    return "".join(out)


def strip_markers(s):
    return "".join(c for c in s if c not in MARKERS)


class Cleaner:
    """Turns markdown into text + style markers, while streaming
    (chunks arrive split at arbitrary points)."""

    LEAD = re.compile(r"^(#{1,6}\s*|[*+-]\s+|>\s*)")

    def __init__(self):
        self.at_start = True
        self.pre = ""
        self.star = 0
        self.bold = False
        self.head = False

    def _stars(self):
        n, self.star = self.star, 0
        if n >= 2 and not self.head:          # ** = bold; * = italic (ignored)
            self.bold = not self.bold
            return B_ON if self.bold else B_OFF
        return ""

    def _inline(self, s):
        out = []
        for ch in s:
            if ch == "*":
                self.star += 1
                continue
            out.append(self._stars())
            if ch == "`":
                continue
            out.append(ch.upper() if self.head else ch)
        return "".join(out)

    def _start(self, pre):
        s = pre.lstrip(" ")
        m = self.LEAD.match(s)
        out = ""
        if m:
            tok = m.group(0)
            s = s[len(tok):]
            if tok[0] == "#":
                self.head = True
                out = H_ON
            elif tok[0] in "*+-":
                out = "- "
        return out + self._inline(s)

    def _close(self):
        out = self._stars()
        if self.bold:
            out += B_OFF
            self.bold = False
        if self.head:
            out += H_OFF
            self.head = False
        return out

    def feed(self, text):
        out = []
        for ch in text:
            if self.at_start:
                if ch == "\n":
                    out.append(self._start(self.pre) + self._close() + "\n")
                    self.pre = ""
                    continue
                self.pre += ch
                if ch not in "#*+-> " or len(self.pre) >= 8:
                    out.append(self._start(self.pre))
                    self.pre = ""
                    self.at_start = False
                continue
            if ch == "\n":
                out.append(self._close() + "\n")
                self.at_start = True
            else:
                out.append(self._inline(ch))
        return to_ascii("".join(out))

    def flush(self):
        rest = self._start(self.pre) if self.pre else ""
        self.pre = ""
        self.at_start = True
        return to_ascii(rest + self._close())


class Wrapper:
    """Word wrap at a fixed width, while streaming. Markers have zero
    width. Lists get a hanging indent; in text format headings are
    underlined with '='."""

    LIST = re.compile(r"-|\d{1,2}[.)]")

    def __init__(self, width, underline):
        self.width = width
        self.underline = underline
        self.col = 0
        self.word = ""
        self.blank = 0
        self.indent = 0
        self.first = True        # no word yet on this logical line
        self.in_head = False
        self.ul_pending = False
        self.hmax = 0
        self.wrapped = False     # just wrapped: skip spaces

    def _newline_wrap(self, out):
        out.append("\n" + " " * self.indent)
        self.col = self.indent
        self.wrapped = True

    def _put_word(self, out):
        w, self.word = self.word, ""
        if not w:
            return
        vis = strip_markers(w)
        if self.first and self.col == 0 and self.LIST.fullmatch(vis):
            self.indent = len(vis) + 1
        self.first = False
        if self.col + len(vis) > self.width and self.col > self.indent:
            self._newline_wrap(out)
        if self.col + len(vis) > self.width:          # word longer than the line
            w = vis
            while self.col + len(w) > self.width:
                cut = self.width - self.col
                out.append(w[:cut])
                w = w[cut:]
                self._newline_wrap(out)
            vis = w
        out.append(w)
        self.col += len(vis)
        if vis:
            self.wrapped = False
        if vis:
            self.blank = 0
        if self.in_head or self.ul_pending:
            self.hmax = max(self.hmax, self.col)

    def feed(self, text):
        out = []
        for ch in text:
            if ch == "\n":
                self._put_word(out)
                if self.ul_pending:
                    self.ul_pending = False
                    if self.underline and self.hmax:
                        out.append("\n" + "=" * min(self.hmax, self.width))
                        self.col = 1
                if self.col == 0:
                    self.blank += 1
                    if self.blank > 1:
                        continue
                out.append("\n")
                self.col = 0
                self.indent = 0
                self.first = True
            elif ch == " ":
                self._put_word(out)
                if 0 < self.col < self.width and not self.wrapped:
                    out.append(" ")
                    self.col += 1
            else:
                if ch == H_ON:
                    self.in_head, self.hmax = True, 0
                elif ch == H_OFF:
                    self.in_head, self.ul_pending = False, True
                self.word += ch
        return "".join(out)

    def flush(self):
        out = []
        self._put_word(out)
        if self.ul_pending and self.underline and self.hmax:
            out.append("\n" + "=" * min(self.hmax, self.width))
        self.ul_pending = False
        return "".join(out)


# ------------------------------------------------------------- Gemini API
def gemini_stream(cfg, contents, push):
    """Runs in a thread. push((kind, value)) with kind text/info/error/done."""
    models = cfg["models"]
    for i, model in enumerate(models):
        body = {
            "systemInstruction": {"parts": [{"text": cfg["system"]}]},
            "contents": contents,
        }
        req = urllib.request.Request(
            API_URL.format(model=model),
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "x-goog-api-key": cfg["api_key"]},
            method="POST")
        got_text = False
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                for raw in resp:
                    line = raw.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    try:
                        obj = json.loads(line[5:].strip())
                    except ValueError:
                        continue
                    for cand in obj.get("candidates", [])[:1]:
                        for part in cand.get("content", {}).get("parts", []):
                            if part.get("thought"):
                                continue
                            t = part.get("text")
                            if t:
                                got_text = True
                                push(("text", t))
            push(("done", model))
            return
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read().decode("utf-8", "replace"))
                msg = detail.get("error", {}).get("message", str(e))
            except Exception:
                msg = str(e)
            retry = e.code in (404, 429, 500, 503) and not got_text
            if retry and i + 1 < len(models):
                push(("info", (model, models[i + 1])))
                print(f"  {model}: HTTP {e.code} {msg[:120]}", flush=True)
                continue
            push(("error", f"HTTP {e.code}: {msg[:200]}"))
            return
        except Exception as e:                      # network, timeout...
            push(("error", str(e)[:200]))
            return


def fake_stream(cfg, contents, push):
    q = contents[-1]["parts"][0]["text"]
    answer = (
        "## Test answer\n\n"
        f"You wrote: **{q}**. This is a *canned* answer to test the "
        "layout: café, naïve, città, “quotes” and a long dash — "
        "here. A list:\n\n"
        "* first item **long enough** to wrap at least once on the screen\n"
        "* second item\n\n"
        "1. numbered step, also long enough to wrap onto a second line\n"
        "2. second step\n\n"
        "### Second part\n"
        + "Filler text to test the pause at the end of the screen. " * 8
        + "\nThe end."
    )
    for i in range(0, len(answer), 7):
        push(("text", answer[i:i + 7]))
        time.sleep(0.01)
    push(("done", "fake"))


# --------------------------------------------------------------- session
class Session:
    def __init__(self, reader, writer, cfg, fake):
        self.r, self.w, self.cfg, self.fake = reader, writer, cfg, fake
        self.t = TEXT[cfg["lang"]]
        self.history = []
        self.width = 39
        self.format = cfg["format"]
        self.pending_cr = False
        self.style_on = False

    # -- telnet I/O
    async def send(self, s):
        self.w.write(s.replace("\n", "\r\n").encode("ascii", "replace"))
        await self.w.drain()

    def styled(self, s):
        """Converts the markers: inverse video in ANSI, nothing in text."""
        out = []
        for ch in s:
            if ch in (B_ON, H_ON):
                if self.format == "ansi" and not self.style_on:
                    out.append(ANSI_ON)
                self.style_on = True
            elif ch in (B_OFF, H_OFF):
                if self.format == "ansi" and self.style_on:
                    out.append(ANSI_OFF)
                self.style_on = False
            else:
                out.append(ch)
        return "".join(out)

    async def getch(self):
        """One useful byte from the client, handling telnet IAC commands."""
        while True:
            b = await self.r.read(1)
            if not b:
                raise ConnectionError
            c = b[0]
            if c == IAC:
                cmd = (await self.r.read(1) or b"\0")[0]
                if cmd in (DO, DONT, WILL, WONT):
                    opt = (await self.r.read(1) or b"\0")[0]
                    if cmd == DO:
                        self.w.write(bytes([IAC, WONT, opt]))
                    elif cmd == WILL:
                        self.w.write(bytes([IAC, DONT, opt]))
                    continue
                if cmd == SB:
                    prev = 0
                    while True:
                        x = (await self.r.read(1) or b"\xf0")[0]
                        if prev == IAC and x == SE:
                            break
                        prev = x
                    continue
                if cmd != IAC:
                    continue
            if self.pending_cr and c in (0, 10):     # CR LF / CR NUL
                self.pending_cr = False
                continue
            self.pending_cr = (c == 13)
            return c

    async def readline(self, maxlen=240):
        buf = ""
        while True:
            c = await self.getch()
            if c in (13, 10):
                await self.send("\n")
                return buf
            if c in (8, 127):
                if buf:
                    buf = buf[:-1]
                    if self.cfg["echo"]:
                        await self.send("\b \b")
                continue
            if 32 <= c < 127 and len(buf) < maxlen:
                buf += chr(c)
                if self.cfg["echo"]:
                    await self.send(chr(c))

    # -- main flow
    async def run(self):
        t = self.t
        await self.send(f"\n{t['title']}\n\n")
        if not self.cfg["api_key"] and not self.fake:
            await self.send(t["nokey"] + "\n")
            return
        await self.send(t["cols"])
        ans = (await self.readline(4)).strip()
        self.width = {"6": 64, "8": 80}.get(ans[:1], 40) - 1
        await self.send(t["fmt"].format(t["fmt_names"][self.cfg["format"]]))
        ans = (await self.readline(4)).strip()
        self.format = {"1": "plain", "2": "ansi"}.get(ans[:1], self.cfg["format"])
        await self.send("\n" + t["help"] + "\n\n")
        while True:
            await self.send("> ")
            line = (await self.readline()).strip()
            if not line:
                continue
            cmd = line.upper()
            if cmd in ("/Q", "/QUIT", "/BYE"):
                await self.send(t["bye"] + "\n")
                return
            if cmd in ("/N", "/NEW"):
                self.history = []
                await self.send(t["new"] + "\n\n")
                continue
            if cmd in ("/H", "/HELP", "?"):
                await self.send(t["help"] + "\n\n")
                continue
            await self.ask(line)

    async def ask(self, question):
        loop = asyncio.get_running_loop()
        q = asyncio.Queue()
        push = lambda item: loop.call_soon_threadsafe(q.put_nowait, item)
        contents = self.history + [{"role": "user", "parts": [{"text": question}]}]
        fn = fake_stream if self.fake else gemini_stream
        threading.Thread(target=fn, args=(self.cfg, contents, push),
                         daemon=True).start()

        cleaner = Cleaner()
        wrap = Wrapper(self.width, underline=(self.format == "plain"))
        full, lines, waiting = [], 0, True
        page = max(4, self.cfg["rows"] - 2)
        self.style_on = False
        await self.send(self.t["wait"])

        async def emit(s):
            nonlocal lines
            for piece in re.split(r"(\n)", s):
                if not piece:
                    continue
                if piece != "\n":
                    await self.send(self.styled(piece))
                    continue
                await self.send("\n")
                lines += 1
                if lines >= page:
                    resume = self.style_on and self.format == "ansi"
                    if resume:
                        await self.send(ANSI_OFF)
                    await self.send(self.t["more"])
                    await self.getch()
                    await self.send("\r" + " " * len(self.t["more"]) + "\r")
                    if resume:
                        await self.send(ANSI_ON)
                    lines = 0

        async def finish():
            await emit(wrap.feed(cleaner.flush()) + wrap.flush())
            if self.style_on and self.format == "ansi":
                await self.send(ANSI_OFF)
            self.style_on = False

        while True:
            kind, val = await q.get()
            if waiting and kind in ("text", "error", "info", "done"):
                await self.send("\r" + " " * len(self.t["wait"]) + "\r")
                waiting = False
            if kind == "text":
                full.append(val)
                await emit(wrap.feed(cleaner.feed(val)))
            elif kind == "info":
                await emit(wrap.feed(self.t["switch"].format(*val) + "\n"))
            elif kind == "error":
                await finish()
                await self.send("\n" + self.t["err"].format(to_ascii(val)) + "\n\n")
                return
            elif kind == "done":
                await finish()
                await self.send("\n\n")
                break

        self.history = contents + [{"role": "model",
                                    "parts": [{"text": "".join(full)}]}]
        keep = self.cfg["history"] * 2
        self.history = self.history[-keep:] if keep > 0 else []


async def main():
    ap = argparse.ArgumentParser(description="Telnet bridge to Gemini for the TI-99/4A")
    ap.add_argument("--config", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "ti_ai_bridge.ini"))
    ap.add_argument("--fake", action="store_true",
                    help="canned answers, Gemini not used")
    ap.add_argument("--port", type=int, help="port (overrides the ini file)")
    args = ap.parse_args()

    cfg = load_config(args.config)
    if args.port:
        cfg["port"] = args.port

    async def handle(reader, writer):
        peer = writer.get_extra_info("peername")
        print(f"Connected: {peer}", flush=True)
        try:
            await Session(reader, writer, cfg, args.fake).run()
        except (ConnectionError, asyncio.IncompleteReadError, OSError):
            pass
        finally:
            print(f"Closed:    {peer}", flush=True)
            try:
                writer.close()
            except Exception:
                pass

    server = await asyncio.start_server(handle, cfg["host"], cfg["port"])
    mode = "FAKE" if args.fake else ", ".join(cfg["models"])
    print(f"TI AI BRIDGE listening on {cfg['host']}:{cfg['port']}  [{mode}]",
          flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
