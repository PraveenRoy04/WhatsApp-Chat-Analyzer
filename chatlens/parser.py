"""Read a WhatsApp chat export (.txt) into a tidy table, one row per message.

Supported export styles (dates are read day-first):
  Android, 24-hour:  12/03/2024, 18:45 - Asha: Hello
  Android, 12-hour:  12/03/24, 6:45 pm - Asha: Hello
  iPhone:            [12/03/24, 18:45:10] Asha: Hello
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

# Message kinds
TEXT, MEDIA, DELETED, SYSTEM = "text", "media", "deleted", "system"

_HEADER = re.compile(
    r"^\[?(?P<date>\d{1,2}/\d{1,2}/\d{2,4}),?\s"
    r"(?P<time>\d{1,2}:\d{2}(?::\d{2})?(?:[\s\u202f]?[apAP]\.?[mM]\.?)?)"
    r"(?:\]\s|\s-\s)",
    re.MULTILINE,
)
_AUTHOR = re.compile(r"^(?P<author>[^:\n]{1,60}?):\s")
_EDITED = re.compile(r"\s*<This message was edited>\s*$")
_MEDIA_TEXT = {
    "<media omitted>", "image omitted", "video omitted", "audio omitted", "sticker omitted",
    "gif omitted", "document omitted", "contact card omitted",
}
_DELETED_TEXT = {"this message was deleted", "you deleted this message"}
_INVISIBLE = dict.fromkeys(map(ord, "\u200e\u200f\u202a\u202c"), None)


@dataclass
class ParseResult:
    messages: pd.DataFrame
    skipped_lines: int


def _timestamp(date: str, time: str) -> pd.Timestamp:
    time = time.replace("\u202f", " ").replace(".", "").upper()
    return pd.to_datetime(f"{date} {time}", dayfirst=True)


def _classify(text: str) -> str:
    lowered = text.strip().lower()
    if lowered in _MEDIA_TEXT or lowered.endswith(" omitted") and len(lowered) < 30:
        return MEDIA
    if lowered in _DELETED_TEXT:
        return DELETED
    return TEXT


def parse_chat(raw: str) -> ParseResult:
    """Parse an exported chat. Raises ValueError if the text has no WhatsApp messages."""
    raw = raw.translate(_INVISIBLE).replace("\r\n", "\n")
    headers = list(_HEADER.finditer(raw))
    if not headers:
        raise ValueError(
            "This doesn't look like a WhatsApp export. In WhatsApp open the chat, "
            "choose More → Export chat → Without media, and upload the .txt file."
        )
    skipped = len(raw[: headers[0].start()].strip().splitlines())

    rows = []
    for i, header in enumerate(headers):
        end = headers[i + 1].start() if i + 1 < len(headers) else len(raw)
        body = raw[header.end():end].strip()
        author_match = _AUTHOR.match(body)
        if author_match:
            author, text = author_match["author"].strip(), body[author_match.end():]
            edited = bool(_EDITED.search(text))
            text = _EDITED.sub("", text)
            kind = _classify(text)
        else:  # "Asha added Ravi", encryption notice, etc.
            author, text, edited, kind = None, body, False, SYSTEM
        rows.append({
            "timestamp": _timestamp(header["date"], header["time"]),
            "author": author,
            "text": text,
            "kind": kind,
            "edited": edited,
        })

    df = pd.DataFrame(rows).sort_values("timestamp", kind="stable").reset_index(drop=True)
    return ParseResult(messages=df, skipped_lines=skipped)
