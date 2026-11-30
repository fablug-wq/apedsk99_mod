#!/usr/bin/env python3
"""TI WEB BRIDGE - read web pages from a TI-99/4A running APEDSK TERMINAL.

The PC runs this script; the TI calls it like a BBS (telnet, PC's address,
port 2326). The PC fetches the page (https too), turns it into plain text
wrapped for the TI's screen, and sends it a page at a time.

    python3 ti_web_bridge.py [--port 2326] [--cols 40] [--rows 23]

Standard library only. If `trafilatura` is installed (pip install
trafilatura) the READ mode uses it to keep only the article; otherwise a
built-in extractor (<article>/<main>, menus and footers dropped) is used.

Commands at the prompt (ENTER alone = next page):
  an address    open it (https:// is added if missing)
  ?words        search (DuckDuckGo)
  a number      follow that link
  P             previous page          T   back to the top
  L             list of links          B   previous address (back)
  M             mode: READ (article) / FULL (whole page)
  Q             quit
"""

import argparse
import html
import re
import socket
import socketserver
import ssl
import textwrap
import unicodedata
import urllib.parse
import urllib.request
from html.parser import HTMLParser

import warnings
warnings.filterwarnings("ignore", message=".*SOCKS support.*")  # urllib3, via trafilatura

try:
    import trafilatura
except ImportError:
    trafilatura = None

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
MAX_BYTES = 3 * 1024 * 1024
SEARCH = "https://html.duckduckgo.com/html/?q="

# ----------------------------------------------------------------- text
ASCII_MAP = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
    "–": "-", "—": "-", "−": "-", "‐": "-", "‑": "-",
    "…": "...", " ": " ", " ": " ", " ": " ",
    "•": "*", "·": "*", "€": "EUR", "£": "GBP",
    "°": " gradi", "×": "x", "ß": "ss", "æ": "ae",
    "œ": "oe", "ø": "o", "ł": "l", "©": "(c)",
    "®": "(R)", "™": "(TM)", "→": "->", "←": "<-",
}


def to_ascii(s):
    """what the TI's font can show: accents dropped, quotes and dashes plain"""
    out = []
    for ch in s:
        if ch in ASCII_MAP:
            out.append(ASCII_MAP[ch])
        elif ord(ch) < 128:
            out.append(ch)
        else:
            base = unicodedata.normalize("NFKD", ch)
            base = "".join(c for c in base if ord(c) < 128 and not unicodedata.combining(c))
            out.append(base)
    s = "".join(out)
    return "".join(c for c in s if c in "\n" or 32 <= ord(c) < 127)


# ------------------------------------------------------- HTML -> blocks
SKIP = {"script", "style", "noscript", "svg", "template", "head", "iframe",
        "canvas", "select", "button", "form"}
CHROME = {"nav", "footer", "header", "aside"}       # dropped in READ mode
BLOCK = {"p", "div", "section", "article", "main", "br", "li", "ul", "ol",
         "table", "tr", "blockquote", "pre", "dd", "dt", "dl", "figure",
         "figcaption", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "header",
         "footer", "nav", "aside", "td", "th"}
CHROME_HINT = re.compile(r"(^|[\s_-])(nav|menu|footer|cookie|banner|sidebar|"
                         r"breadcrumb|share|social|newsletter|related|promo|"
                         r"advert|ads?|popup|modal|consent|skip)([\s_-]|$)", re.I)


class Page(HTMLParser):
    """Text blocks and links of a page. Every element is tagged with whether
    it lies inside page chrome (nav, footer, cookie banners...) and inside
    <article>/<main>, so READ mode can keep only the content."""

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.stack = []             # (tag, chrome, content)
        self.skip = 0
        self.blocks = []            # [text, chrome, content, kind]
        self.cur = []
        self.links = []             # (text, url)
        self.link = None            # [href, text parts]
        self.title = ""
        self.in_title = False
        self.has_content = False

    def _state(self):
        if not self.stack:
            return False, False
        return self.stack[-1][1], self.stack[-1][2]

    def _flush(self, kind="p"):
        text = re.sub(r"\s+", " ", "".join(self.cur)).strip()
        self.cur = []
        if text:
            chrome, content = self._state()
            self.blocks.append([text, chrome, content, kind])

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self.in_title = True
        if self.skip or tag in SKIP:
            if tag in SKIP and tag not in ("br", "hr"):
                self.skip += 1
            return
        if tag in BLOCK:
            self._flush()
        if tag in ("br", "hr", "img", "meta", "link", "input", "wbr", "source"):
            if tag == "img" and a.get("alt") and self.link:
                self.link[1].append(a["alt"])
            return
        chrome, content = self._state()
        hint = " ".join(filter(None, [a.get("class"), a.get("id"), a.get("role")]))
        if tag in CHROME or (hint and CHROME_HINT.search(hint)) \
                or a.get("aria-hidden") == "true" or "hidden" in a:
            chrome = True
        if tag in ("article", "main") or a.get("role") == "main":
            content = True
            self.has_content = True
        self.stack.append((tag, chrome, content))
        if tag == "li":
            self.cur.append("- ")
        if tag == "a" and a.get("href"):
            self.link = [a["href"], []]

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if self.skip:
            if tag in SKIP:
                self.skip -= 1
            return
        if tag == "a" and self.link:
            href, parts = self.link
            self.link = None
            text = re.sub(r"\s+", " ", "".join(parts)).strip()
            url = urllib.parse.urljoin(self.base, href)
            if text and url.startswith(("http://", "https://")):
                self.links.append((text, url))
                n = len(self.links)
                self.cur.append("[%d]" % n)
        if tag in BLOCK:
            self._flush("h" if tag in ("h1", "h2", "h3") else "p")
        # pop up to the matching tag (HTML is often badly nested)
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.skip:
            return
        self.cur.append(data)
        if self.link is not None:
            self.link[1].append(data)

    def close(self):
        super().close()
        self._flush()


def parse(raw, url):
    p = Page(url)
    try:
        p.feed(raw)
        p.close()
    except Exception:
        pass
    return p


def blocks_full(p):
    return [(t, k) for t, chrome, content, k in p.blocks]


def blocks_read(p, raw, url):
    if trafilatura is not None:
        try:
            text = trafilatura.extract(raw, url=url, include_links=False,
                                       include_tables=True, favor_recall=True)
        except Exception:
            text = None
        if text and len(text) > 200:
            return [(line, "p") for line in text.split("\n") if line.strip()]
    keep = [(t, k) for t, chrome, content, k in p.blocks
            if not chrome and (content or not p.has_content)]
    # very short lines outside headings are usually leftover menu items
    out = [(t, k) for t, k in keep if k == "h" or len(t) > 25 or t.endswith((".", ":", "?", "!"))]
    return out or blocks_full(p)


# ------------------------------------------------------------- fetching
def fetch(url):
    """(final url, html text) or raises"""
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "text/html,text/plain;q=0.9,*/*;q=0.5",
        "Accept-Language": "it,en;q=0.8"})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        ctype = r.headers.get("Content-Type", "")
        data = r.read(MAX_BYTES)
        charset = r.headers.get_content_charset()
        final = r.geturl()
    if not charset:
        m = re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', data[:4000], re.I)
        charset = m.group(1).decode() if m else "utf-8"
    try:
        text = data.decode(charset, "replace")
    except LookupError:
        text = data.decode("utf-8", "replace")
    if "html" not in ctype and "<html" not in text[:2000].lower():
        text = "<pre>" + html.escape(text) + "</pre>"
    return final, text


def normalise(addr):
    addr = addr.strip()
    if addr.startswith("?"):
        return SEARCH + urllib.parse.quote_plus(addr[1:].strip())
    if not re.match(r"^https?://", addr, re.I):
        addr = "https://" + addr
    return addr


def unwrap_ddg(url):
    """DuckDuckGo result links go through a redirect: take the real address"""
    q = urllib.parse.urlparse(url)
    if q.netloc.endswith("duckduckgo.com") and q.path.startswith("/l/"):
        u = urllib.parse.parse_qs(q.query).get("uddg")
        if u:
            return u[0]
    return url


# ------------------------------------------------------------ the session
class Session(socketserver.BaseRequestHandler):
    cols = 40
    rows = 23
    plain = False                     # True: no ANSI clear screen

    # --- telnet-ish I/O
    def send(self, s):
        data = to_ascii(s).replace("\r\n", "\n").replace("\n", "\r\n")
        self.request.sendall(data.encode("ascii", "replace"))

    def readline(self, echo=True):
        buf = []
        while True:
            b = self.request.recv(1)
            if not b:
                raise ConnectionError
            c = b[0]
            if c == 255:                        # telnet IAC: skip the command
                cmd = self.request.recv(1)
                if cmd and cmd[0] in (251, 252, 253, 254):
                    self.request.recv(1)
                elif cmd and cmd[0] == 250:     # subnegotiation up to IAC SE
                    prev = 0
                    while True:
                        x = self.request.recv(1)
                        if not x or (prev == 255 and x[0] == 240):
                            break
                        prev = x[0]
                continue
            if c in (13, 10):
                if c == 13:
                    self.request.settimeout(0.05)
                    try:
                        nxt = self.request.recv(1, socket.MSG_PEEK)
                        if nxt in (b"\n", b"\0"):
                            self.request.recv(1)
                    except (socket.timeout, BlockingIOError):
                        pass
                    finally:
                        self.request.settimeout(None)
                if echo:
                    self.send("\n")
                return "".join(buf)
            if c in (8, 127):
                if buf:
                    buf.pop()
                    if echo:
                        self.request.sendall(b"\x08 \x08")
                continue
            if 32 <= c < 127:
                buf.append(chr(c))
                if echo:
                    self.request.sendall(bytes([c]))

    # --- layout
    def page_rows(self):
        """text lines per screen: the prompt takes one row, and one more is
        left so the ENTER echoed after the prompt does not scroll"""
        return self.rows - 2

    def wrap(self, blocks):
        w = self.cols - 1                 # never the last column: no double wrap
        lines = []
        for text, kind in blocks:
            if kind == "h":
                if lines and lines[-1]:
                    lines.append("")
                lines += textwrap.wrap(to_ascii(text).upper(), w) or [""]
                lines.append("")
            else:
                lines += textwrap.wrap(to_ascii(text), w, break_long_words=True,
                                       break_on_hyphens=False) or [""]
                if self.gap:
                    lines.append("")
        while lines and not lines[-1]:
            lines.pop()
        return lines

    def setup_page(self, url, raw):
        self.url = url
        self.raw = raw
        self.page = parse(raw, url)
        self.relayout()

    def relayout(self):
        if self.mode == "READ":
            blocks = blocks_read(self.page, self.raw, self.url)
        else:
            blocks = blocks_full(self.page)
        title = to_ascii(re.sub(r"\s+", " ", self.page.title).strip()) or self.url
        head = textwrap.wrap(title, self.cols - 1)[:2]
        host = urllib.parse.urlparse(self.url).netloc
        head.append(("%s  %s" % (self.mode, host))[: self.cols - 1])
        head.append("-" * (self.cols - 1))
        self.lines = head + self.wrap(blocks)
        self.top = 0

    def show(self):
        n = self.page_rows()
        chunk = self.lines[self.top: self.top + n]
        if self.ansi:
            self.request.sendall(b"\x1b[2J\x1b[H")      # clear, cursor home
        else:
            self.send("\n")
        self.send("\n".join(chunk) + "\n")
        last = self.top + n >= len(self.lines)
        page = self.top // n + 1
        pages = max(1, (len(self.lines) + n - 1) // n)
        if self.cols >= 64:
            hint = "ENTER=avanti P=su L=link n=apri U/indirizzo B=indietro M=modo Q=esci"
        else:
            hint = "ENTER P L n B M Q"
        tag = "FINE" if last else "%d/%d" % (page, pages)
        self.send(("[%s] %s> " % (tag, hint))[: self.cols - 1])

    def show_links(self):
        links = self.page.links
        if not links:
            self.send("\nNessun link.\n")
            return
        out = []
        for i, (text, url) in enumerate(links, 1):
            host = urllib.parse.urlparse(unwrap_ddg(url)).netloc
            out += textwrap.wrap("%d %s (%s)" % (i, to_ascii(text), host), self.cols - 1)
        self.lines_backup = (self.lines, self.top)
        self.lines = ["LINK"] + ["-" * (self.cols - 1)] + out
        self.top = 0

    def open(self, url, push=True):
        url = unwrap_ddg(url)
        self.send("\nApro %s ...\n" % url[: 3 * self.cols])
        try:
            final, raw = fetch(url)
        except Exception as e:
            msg = getattr(e, "reason", None) or getattr(e, "code", None) or e
            self.send("Errore: %s\n" % str(msg)[: 2 * self.cols])
            return False
        if push and getattr(self, "url", None):
            self.history.append(self.url)
        self.setup_page(final, raw)
        return True

    # --- main loop
    def handle(self):
        self.mode = "READ"
        self.history = []
        self.lines = []
        self.top = 0
        self.gap = True
        self.ansi = not Session.plain
        try:
            self.send("\n\nTI WEB BRIDGE\n")
            self.send("Colonne (40/64/80) [%d]: " % self.cols)
            c = self.readline().strip()
            if c in ("32", "40", "64", "80"):
                self.cols = int(c)
            self.send("\nIndirizzo, ?parole per cercare,\nQ per uscire.\n")
            while not self.lines:
                self.send("URL> ")
                addr = self.readline().strip()
                if addr.upper() == "Q":
                    self.send("Ciao!\n")
                    return
                if addr:
                    self.open(normalise(addr))
            self.show()
            while True:
                cmd = self.readline().strip()
                up = cmd.upper()
                n = self.page_rows()
                if up == "":
                    if self.top + n < len(self.lines):
                        self.top += n
                    elif getattr(self, "lines_backup", None):
                        self.lines, self.top = self.lines_backup
                        self.lines_backup = None
                elif up == "Q":
                    self.send("Ciao!\n")
                    return
                elif up == "P":
                    self.top = max(0, self.top - n)
                elif up == "T":
                    self.top = 0
                elif up == "L":
                    self.show_links()
                elif up == "M":
                    self.mode = "FULL" if self.mode == "READ" else "READ"
                    self.relayout()
                elif up == "B":
                    if self.history:
                        self.open(self.history.pop(), push=False)
                    else:
                        self.send("Nessuna pagina prima.\n")
                elif up == "U":
                    self.send("URL> ")
                    addr = self.readline().strip()
                    if addr:
                        self.open(normalise(addr))
                elif cmd.isdigit():
                    i = int(cmd)
                    if 1 <= i <= len(self.page.links):
                        self.lines_backup = None
                        self.open(self.page.links[i - 1][1])
                    else:
                        self.send("Link %d non c'e'.\n" % i)
                elif len(cmd) > 1:
                    self.lines_backup = None
                    self.open(normalise(cmd))
                self.show()
        except (ConnectionError, OSError):
            pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=2326)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--cols", type=int, default=40, help="default width (asked at login)")
    ap.add_argument("--rows", type=int, default=23,
                    help="text rows on the TI (24 minus the status line)")
    ap.add_argument("--plain", action="store_true",
                    help="no ANSI codes (screen not cleared between pages)")
    a = ap.parse_args()
    Session.cols = a.cols
    Session.rows = a.rows
    Session.plain = a.plain
    print("TI WEB BRIDGE on port %d%s" % (a.port, "" if trafilatura else
          " (trafilatura not installed: built-in READ mode)"))
    with Server((a.host, a.port), Session) as s:
        s.serve_forever()


if __name__ == "__main__":
    main()
