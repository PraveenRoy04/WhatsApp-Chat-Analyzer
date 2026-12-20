"""Turn parsed messages into insights: conversations, replies, rhythm, people, language."""

from __future__ import annotations

import string
from collections import Counter

import pandas as pd

from .parser import DELETED, MEDIA, SYSTEM, TEXT
from .text import count_phrases, count_words, emojis_in, links_in

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
NIGHT_HOURS = range(0, 5)


# --------------------------------------------------------------------------- preparation
def enrich(messages: pd.DataFrame, session_gap_minutes: int = 60) -> pd.DataFrame:
    """Add conversation sessions and reply information to people's messages.

    A new *conversation* starts after `session_gap_minutes` of silence.
    A *reply* is a message whose author differs from the previous message's author
    in the same conversation; its reply time is the gap to that previous message.
    """
    df = messages[messages["kind"] != SYSTEM].copy().reset_index(drop=True)
    gap = df["timestamp"].diff().dt.total_seconds().div(60)
    df["starts_conversation"] = gap.isna() | (gap > session_gap_minutes)
    df["conversation"] = df["starts_conversation"].cumsum()
    previous_author = df["author"].shift()
    df["is_reply"] = ~df["starts_conversation"] & (df["author"] != previous_author)
    df["reply_to"] = previous_author.where(df["is_reply"])
    df["reply_minutes"] = gap.where(df["is_reply"])
    df["n_words"] = df["text"].where(df["kind"] == TEXT, "").str.split().str.len().fillna(0).astype(int)
    df["emojis"] = df["text"].map(emojis_in)
    df["links"] = df["text"].map(lambda t: len(links_in(t)))
    df["date"] = df["timestamp"].dt.date
    df["hour"] = df["timestamp"].dt.hour
    df["weekday"] = df["timestamp"].dt.day_name()
    return df


def in_period(df: pd.DataFrame, start, end) -> pd.DataFrame:
    return df[(df["date"] >= start) & (df["date"] <= end)]


def anonymise(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    """Replace names with 'Person A', 'Person B', ... (most active first) for safe sharing."""
    order = df["author"].value_counts().index
    labels = [f"Person {string.ascii_uppercase[i % 26]}{'' if i < 26 else i // 26}" for i in range(len(order))]
    mapping = dict(zip(order, labels))
    out = df.copy()
    out["author"] = out["author"].map(mapping)
    out["reply_to"] = out["reply_to"].map(mapping)
    return out, mapping


# --------------------------------------------------------------------------- headline numbers
def longest_streak(dates) -> int:
    """Most consecutive calendar days with at least one message."""
    days = sorted(set(pd.to_datetime(pd.Series(list(dates))).dt.normalize()))
    best = run = 1 if days else 0
    for prev, cur in zip(days, days[1:]):
        run = run + 1 if (cur - prev).days == 1 else 1
        best = max(best, run)
    return best


def overview(df: pd.DataFrame) -> dict:
    per_day = df.groupby("date").size()
    conversations = df.groupby("conversation").size()
    span = (df["timestamp"].max() - df["timestamp"].min()).days + 1 if len(df) else 0
    return {
        "messages": len(df),
        "people": df["author"].nunique(),
        "words": int(df["n_words"].sum()),
        "media": int((df["kind"] == MEDIA).sum()),
        "links": int(df["links"].sum()),
        "deleted": int((df["kind"] == DELETED).sum()),
        "days_span": span,
        "active_days": int(per_day.size),
        "longest_streak": longest_streak(per_day.index),
        "busiest_day": (per_day.idxmax(), int(per_day.max())) if len(per_day) else (None, 0),
        "conversations": int(conversations.size),
        "avg_conversation_length": float(conversations.mean()) if len(conversations) else 0.0,
        "median_reply_minutes": float(df["reply_minutes"].median()) if df["is_reply"].any() else None,
    }


# --------------------------------------------------------------------------- people
def people(df: pd.DataFrame) -> pd.DataFrame:
    """One row per person with volume, style and responsiveness."""
    g = df.groupby("author")
    text_msgs = df[df["kind"] == TEXT].groupby("author").size()
    table = pd.DataFrame({
        "messages": g.size(),
        "words_per_message": (g["n_words"].sum() / text_msgs).round(1),
        "media": g["kind"].apply(lambda k: int((k == MEDIA).sum())),
        "links": g["links"].sum(),
        "emojis": g["emojis"].apply(lambda e: sum(map(len, e))),
        "deleted": g["kind"].apply(lambda k: int((k == DELETED).sum())),
        "edited": g["edited"].sum(),
        "conversations_started": g["starts_conversation"].sum(),
        "median_reply_minutes": g["reply_minutes"].median().round(1),
        "night_share": g["hour"].apply(lambda h: h.isin(NIGHT_HOURS).mean() * 100).round(1),
        "favourite_emoji": g["emojis"].apply(
            lambda e: Counter(x for row in e for x in row).most_common(1)[0][0] if any(e) else "–"
        ),
    }).fillna({"words_per_message": 0})
    table.insert(1, "share", (table["messages"] / table["messages"].sum() * 100).round(1))
    return table.sort_values("messages", ascending=False)


def badges(table: pd.DataFrame, min_messages: int = 10) -> dict[str, list[str]]:
    """Light-hearted titles for the people who stand out on a measure."""
    regulars = table[table["messages"] >= min_messages]
    result: dict[str, list[str]] = {name: [] for name in table.index}
    if len(regulars) < 2:
        return result

    def top(column: str, label: str, largest: bool = True, threshold: float | None = None) -> None:
        values = regulars[column].dropna()
        if values.empty:
            return
        name = values.idxmax() if largest else values.idxmin()
        if threshold is None or values[name] >= threshold:
            result[name].append(label)

    top("messages", "Most active")
    top("conversations_started", "Conversation starter")
    top("median_reply_minutes", "Fastest replier", largest=False)
    top("words_per_message", "Storyteller")
    top("emojis", "Emoji champion", threshold=1)
    top("media", "Media sharer", threshold=1)
    top("night_share", "Night owl", threshold=15)
    return result


def reply_matrix(df: pd.DataFrame, top_n: int = 8) -> pd.DataFrame:
    """How often each person (rows) replies directly to each other person (columns)."""
    names = df["author"].value_counts().head(top_n).index
    replies = df[df["is_reply"] & df["author"].isin(names) & df["reply_to"].isin(names)]
    matrix = pd.crosstab(replies["author"], replies["reply_to"])
    return matrix.reindex(index=names, columns=names, fill_value=0)


# --------------------------------------------------------------------------- rhythm
def rhythm(df: pd.DataFrame) -> pd.DataFrame:
    """Messages per weekday (rows) and hour of day (columns), all 7 × 24 cells present."""
    grid = pd.crosstab(df["weekday"], df["hour"])
    return grid.reindex(index=WEEKDAYS, columns=range(24), fill_value=0)


def weekly_activity(df: pd.DataFrame, top_n: int = 6) -> pd.DataFrame:
    """Messages per week for the most active people, the rest grouped as 'Others'."""
    names = set(df["author"].value_counts().head(top_n).index)
    who = df["author"].where(df["author"].isin(names), "Others")
    week = df["timestamp"].dt.to_period("W-SUN").dt.start_time
    return pd.crosstab(week, who).rename_axis(index="week", columns="person")


# --------------------------------------------------------------------------- language
def _texts(df: pd.DataFrame, author: str | None = None) -> pd.Series:
    rows = df[df["kind"] == TEXT]
    if author:
        rows = rows[rows["author"] == author]
    return rows["text"]


def top_words(df: pd.DataFrame, author: str | None = None, n: int = 15) -> pd.DataFrame:
    return pd.DataFrame(count_words(_texts(df, author)).most_common(n), columns=["word", "count"])


def top_phrases(df: pd.DataFrame, author: str | None = None, n: int = 10, min_count: int = 2) -> pd.DataFrame:
    common = [(p, c) for p, c in count_phrases(_texts(df, author)).most_common(n) if c >= min_count]
    return pd.DataFrame(common, columns=["phrase", "count"])


def top_emojis(df: pd.DataFrame, author: str | None = None, n: int = 10) -> pd.DataFrame:
    rows = df if author is None else df[df["author"] == author]
    counter = Counter(e for row in rows["emojis"] for e in row)
    return pd.DataFrame(counter.most_common(n), columns=["emoji", "count"])
