from pathlib import Path

import pandas as pd
import pytest

from chatlens import insights, parse_chat
from chatlens.parser import DELETED, MEDIA, SYSTEM, TEXT
from chatlens.text import words

ANDROID = """12/03/2024, 18:45 - Asha: Hello all 😊
12/03/2024, 18:46 - Asha added Ravi
12/03/2024, 18:50 - Ravi: Hi Asha
this continues on a new line
12/03/2024, 18:52 - Ravi: <Media omitted>
12/03/2024, 18:53 - Asha: This message was deleted
12/03/2024, 22:30 - Ravi: Fixed the bug <This message was edited>
"""
ANDROID_12H = "12/03/24, 6:45\u202fpm - Asha: evening\n13/03/24, 12:05\u202fam - Ravi: late night\n"
IPHONE = "[12/03/24, 18:45:10] Asha: from iphone\n[12/03/24, 18:46:00] Ravi: \u200eimage omitted\n"
SAMPLE = Path(__file__).resolve().parent.parent / "sample_chat.txt"


def sample():
    return insights.enrich(parse_chat(SAMPLE.read_text(encoding="utf-8")).messages)


def test_parse_android_kinds_and_multiline():
    df = parse_chat(ANDROID).messages
    assert list(df["kind"]) == [TEXT, SYSTEM, TEXT, MEDIA, DELETED, TEXT]
    assert df.loc[2, "text"] == "Hi Asha\nthis continues on a new line"
    assert df.loc[5, "text"] == "Fixed the bug" and df.loc[5, "edited"]
    assert pd.isna(df.loc[1, "author"])


def test_parse_12h_and_iphone():
    assert list(parse_chat(ANDROID_12H).messages["timestamp"].dt.hour) == [18, 0]
    iphone = parse_chat(IPHONE).messages
    assert list(iphone["author"]) == ["Asha", "Ravi"] and iphone.loc[1, "kind"] == MEDIA


def test_rejects_non_chat_text():
    with pytest.raises(ValueError):
        parse_chat("just some notes")


def test_conversations_and_replies():
    df = insights.enrich(parse_chat(ANDROID).messages, session_gap_minutes=60)
    assert SYSTEM not in set(df["kind"])
    assert list(df["conversation"]) == [1, 1, 1, 1, 2]  # 18:53 -> 22:30 starts a new conversation
    assert list(df["is_reply"]) == [False, True, False, True, False]
    assert df.loc[1, "reply_to"] == "Asha" and df.loc[1, "reply_minutes"] == 5


def test_streak():
    days = pd.to_datetime(["2025-01-01", "2025-01-02", "2025-01-03", "2025-01-05"]).date
    assert insights.longest_streak(days) == 3


def test_words_drop_filler_links_and_numbers():
    assert words("The project demo is at 5 https://x.io kya scene hai") == ["project", "demo", "scene"]


def test_sample_chat_end_to_end():
    df = sample()
    ov = insights.overview(df)
    assert ov["people"] == 4 and ov["media"] > 0 and ov["links"] > 0 and ov["conversations"] > 50
    table = insights.people(df)
    assert table["share"].sum() == pytest.approx(100, abs=0.5)
    titles = insights.badges(table)
    assert "Fastest replier" in titles["Ravi"] and "Storyteller" in titles["Meera"]
    assert "Conversation starter" in titles["Asha"]
    assert insights.rhythm(df).shape == (7, 24)
    assert (insights.reply_matrix(df).values.diagonal() == 0).all()
    assert not insights.top_words(df).empty and not insights.top_emojis(df).empty


def test_anonymise_hides_every_name():
    hidden, mapping = insights.anonymise(sample())
    assert set(hidden["author"]) == {"Person A", "Person B", "Person C", "Person D"}
    assert not set(mapping) & set(hidden["reply_to"].dropna())
