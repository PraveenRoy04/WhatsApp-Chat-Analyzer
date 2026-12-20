"""Small text helpers: words, links, emojis and two-word phrases."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable

import emoji

URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
WORD = re.compile(r"[^\W\d_][\w']*", re.UNICODE)

# Filler words that say little about what a chat is about (English + common romanised Hindi).
FILLER = frozenset("""
a about above after again all also am an and any are as at be because been before being both but by
can could did do does doing done down during each else even ever every few for from get got had has
have having he her here hers him his how i if in into is it its itself just let like me more most my
no nor not now of off on once only or other our ours out over own same she should so some such than
that the their them then there these they this those through to too under until up us very was we
were what when where which while who whom why will with would you your yours yeah yes ok okay oh hmm
haha hahaha lol na hai hain ho hu hoon tha thi the kya ki ka ke ko se me mein main mai tu tum aap
ye yeh wo woh bhi to toh aur ya par pe nahi nhi haan han ji kar karo kuch abhi bas ek hi sab
""".split())


def words(text: str) -> list[str]:
    """Lower-case words without links, numbers or filler words."""
    text = URL.sub(" ", text.lower())
    return [w for w in WORD.findall(text) if len(w) > 1 and w not in FILLER]


def count_words(texts: Iterable[str]) -> Counter:
    counter: Counter = Counter()
    for text in texts:
        counter.update(words(text))
    return counter


def count_phrases(texts: Iterable[str]) -> Counter:
    """Two-word phrases that appear in a message, e.g. 'project demo'."""
    counter: Counter = Counter()
    for text in texts:
        tokens = words(text)
        counter.update(f"{a} {b}" for a, b in zip(tokens, tokens[1:]))
    return counter


def emojis_in(text: str) -> list[str]:
    return [item["emoji"] for item in emoji.emoji_list(text)]


def links_in(text: str) -> list[str]:
    return URL.findall(text)
