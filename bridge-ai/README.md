# TI AI BRIDGE

Chat with Google Gemini from the TI-99/4A through APEDSK TERMINAL.

The APEDSK99 Ethernet shield cannot do HTTPS, so a small Python script on a PC on the home network acts as a bridge: the TI connects to it over telnet like to any BBS, the script sends the questions to the Gemini API over HTTPS and sends the answers back as plain ASCII, wrapped for the TI screen. Nothing changes on the TI side: no new firmware, no new ROM.

```
TI-99/4A + APEDSK TERMINAL  --telnet-->  PC: ti_ai_bridge.py  --HTTPS-->  Gemini API
```

## What it does

- Asks on connection for the columns (40, 64 or 80) and the format:
  - **text**: headings in upper case underlined with `=`, lists with a hanging indent, bold dropped;
  - **ANSI**: the same layout, with headings and bold in inverse video (`ESC[7m`). Use it with an ANSI entry in the terminal, best in the 40 × 27 bitmap or 64-column modes (in 40-column text mode inverse only covers upper case, digits and some signs).
- Wraps on word boundaries one column short of the screen width, and pauses with `-- MORE --` before the screen scrolls away.
- Turns accented letters and typographic characters into ASCII (`è` → `e'`, curly quotes → `"`, dashes → `-`).
- Streams the answer: the text appears while Gemini writes it.
- Keeps the last few exchanges as context (`history_turns`).
- When a model is out of quota or overloaded (HTTP 429 / 503) it switches to the next one in `models` and says so on screen.

Commands at the `>` prompt: `/N` new chat, `/Q` quit, `/H` help.

## Requirements

- Python 3.8 or later, standard library only.
- A Gemini API key from [Google AI Studio](https://aistudio.google.com/). The free tier is enough to try it, with low daily limits; on the free tier Google may use the conversations to improve its models.
- A PC on the same network as the TI, on while you use the bridge.

## Setup

1. Put `ti_ai_bridge.py` and `ti_ai_bridge.ini` in the same folder.
2. Write the key in `ti_ai_bridge.ini` (`api_key = ...`), or set the `GEMINI_API_KEY` environment variable. Do not commit the key.
3. Start it: `python ti_ai_bridge.py`. On Windows allow the port (2323 by default) through the firewall.
4. In APEDSK TERMINAL add a BBS entry: the PC's IP address, port 2323, local echo off, protocol plain/telnet (or ANSI for the ANSI format).

To test the connection without using the API: `python ti_ai_bridge.py --fake` sends a canned answer with headings, lists, bold and accents.

If Gemini answers with HTTP 404 the model name is not known: put the exact names shown in AI Studio in `models`.

## Settings (`ti_ai_bridge.ini`)

| Key | Meaning |
|---|---|
| `api_key` | Gemini API key |
| `models` | models to try, in order |
| `system_prompt` | replaces the built-in instructions (short answers, light markdown, no tables) |
| `host`, `port` | where the bridge listens |
| `echo` | `yes`: the bridge echoes the typed characters |
| `language` | `en` or `it` for the bridge's own messages |
| `format` | `plain` or `ansi`, the default offered on connection |
| `rows` | screen rows, for the MORE pause |
| `history_turns` | exchanges kept as context |
