"""ChatLens: upload an exported WhatsApp chat and explore how the group really talks.

Run:  streamlit run app.py
Everything runs on your computer; the chat is never sent anywhere.
"""

from __future__ import annotations

import html
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from chatlens import insights, parse_chat

SAMPLE = Path(__file__).with_name("sample_chat.txt")
PALETTE = ["#0F766E", "#F59E0B", "#6366F1", "#E11D48", "#0EA5E9", "#84CC16", "#A855F7", "#94A3B8"]
CHART = dict(template="plotly_white", colorway=PALETTE, margin=dict(l=10, r=10, t=40, b=10),
             font=dict(family="Inter, Segoe UI, sans-serif"))

st.set_page_config(page_title="ChatLens · WhatsApp chat insights", page_icon="🔎", layout="wide")
st.markdown(
    """
    <style>
      .block-container {padding-top: 1.6rem; max-width: 1250px;}
      .hero {background: linear-gradient(120deg, #0F766E 0%, #134E4A 100%); color: #fff;
             padding: 1.4rem 1.8rem; border-radius: 18px; margin-bottom: 1.2rem;}
      .hero h1 {margin: 0; font-size: 2rem; color: #fff;}
      .hero p {margin: .3rem 0 0; opacity: .85;}
      .cards {display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: .8rem; margin-bottom: 1rem;}
      .card {background: #fff; border: 1px solid #E2E8F0; border-radius: 14px; padding: .9rem 1rem;}
      .card .label {font-size: .78rem; color: #64748B; text-transform: uppercase; letter-spacing: .04em;}
      .card .value {font-size: 1.55rem; font-weight: 700; color: #0F172A;}
      .card .hint {font-size: .78rem; color: #94A3B8;}
      .person {border: 1px solid #E2E8F0; border-radius: 14px; padding: 1rem; height: 100%; background: #fff;}
      .person h3 {margin: 0 0 .2rem; font-size: 1.1rem;}
      .badge {display: inline-block; background: #CCFBF1; color: #115E59; border-radius: 999px;
              padding: .1rem .6rem; font-size: .75rem; margin: .15rem .2rem 0 0;}
      .muted {color: #64748B; font-size: .85rem;}
    </style>
    """,
    unsafe_allow_html=True,
)


def cards(items: list[tuple[str, str, str]]) -> None:
    """Render metric cards. Values are escaped because names and dates come from the chat file."""
    body = "".join(
        f'<div class="card"><div class="label">{html.escape(label)}</div>'
        f'<div class="value">{html.escape(value)}</div><div class="hint">{html.escape(hint)}</div></div>'
        for label, value, hint in items
    )
    st.markdown(f'<div class="cards">{body}</div>', unsafe_allow_html=True)


def chart(fig: go.Figure, height: int = 360) -> None:
    fig.update_layout(height=height, **CHART)
    st.plotly_chart(fig, width="stretch")


def minutes(value: float | None) -> str:
    if value is None or pd.isna(value):
        return "–"
    return f"{value:.0f} min" if value < 90 else f"{value / 60:.1f} h"


@st.cache_data(show_spinner="Reading the chat…")
def load(raw: str):
    return parse_chat(raw)


# ----------------------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("### 🔎 ChatLens")
    st.caption("In WhatsApp: open a chat → ⋮ → More → **Export chat** → **Without media**. Upload the .txt below.")
    upload = st.file_uploader("Chat export (.txt)", type="txt")
    use_sample = st.toggle("Explore the sample chat", value=upload is None)
    st.divider()
    gap = st.slider("New conversation after a silence of (minutes)", 15, 240, 60, step=15,
                    help="Used to split the chat into separate conversations.")
    hide_names = st.toggle("Hide real names", help="Shows Person A, Person B, ... so you can share screenshots.")
    st.caption("🔒 Your chat stays on this computer. Nothing is uploaded or stored.")

if upload is not None and not use_sample:
    raw = upload.getvalue().decode("utf-8", errors="replace")
elif use_sample:
    raw = SAMPLE.read_text(encoding="utf-8")
else:
    st.info("Upload a chat export in the sidebar, or switch on the sample chat.")
    st.stop()

try:
    parsed = load(raw)
except ValueError as err:
    st.error(str(err))
    st.stop()

data = insights.enrich(parsed.messages, session_gap_minutes=gap)
if data.empty:
    st.warning("The file only contains system messages.")
    st.stop()

first, last = data["date"].min(), data["date"].max()
with st.sidebar:
    if first < last:
        period = st.slider("Period", min_value=first, max_value=last, value=(first, last), format="DD MMM YYYY")
    else:
        period = (first, last)
df = insights.in_period(data, *period)
if hide_names:
    df, _ = insights.anonymise(df)
if df.empty:
    st.warning("No messages in this period.")
    st.stop()

# ----------------------------------------------------------------------------- header
title = "Sample study group" if use_sample else (upload.name.removesuffix(".txt") if upload else "Your chat")
st.markdown(
    f'<div class="hero"><h1>{html.escape(title)}</h1>'
    f'<p>{period[0]:%d %b %Y} – {period[1]:%d %b %Y} · {df["author"].nunique()} people</p></div>',
    unsafe_allow_html=True,
)

ov = insights.overview(df)
busy_date, busy_count = ov["busiest_day"]
cards([
    ("Messages", f"{ov['messages']:,}", f"{ov['words']:,} words"),
    ("Active days", f"{ov['active_days']}", f"of {ov['days_span']} days"),
    ("Longest streak", f"{ov['longest_streak']} days", "chatting every day"),
    ("Conversations", f"{ov['conversations']}", f"~{ov['avg_conversation_length']:.0f} messages each"),
    ("Typical reply", minutes(ov["median_reply_minutes"]), "median time to answer"),
    ("Busiest day", f"{busy_date:%d %b}" if busy_date else "–", f"{busy_count} messages"),
])

tab_people, tab_rhythm, tab_talk, tab_words, tab_data = st.tabs(
    ["👥 People", "🕒 Rhythm", "💬 Conversations", "🔤 Language", "📄 Data"]
)
table = insights.people(df)
# One colour per person, the same in every chart.
COLORS = {name: PALETTE[i % (len(PALETTE) - 1)] for i, name in enumerate(table.index)}
COLORS["Others"] = PALETTE[-1]

# ----------------------------------------------------------------------------- people
with tab_people:
    st.subheader("Who's who")
    titles = insights.badges(table)
    cols = st.columns(min(4, len(table)))
    for i, (name, row) in enumerate(table.head(8).iterrows()):
        tags = "".join(f'<span class="badge">{html.escape(t)}</span>' for t in titles.get(name, []))
        cols[i % len(cols)].markdown(
            f'<div class="person"><h3>{html.escape(str(name))}</h3>'
            f'<div class="muted">{row["messages"]:,} messages · {row["share"]:.0f}% of the chat</div>'
            f'<div class="muted">replies in {minutes(row["median_reply_minutes"])} · '
            f'favourite {html.escape(str(row["favourite_emoji"]))}</div>{tags}</div>',
            unsafe_allow_html=True,
        )
    st.write("")
    left, right = st.columns([3, 2])
    with left:
        weekly = insights.weekly_activity(df).reset_index().melt(id_vars="week", var_name="person", value_name="messages")
        fig = px.area(weekly, x="week", y="messages", color="person", color_discrete_map=COLORS,
                      title="Messages per week")
        chart(fig)
    with right:
        fig = px.pie(table.reset_index().head(8), names="author", values="messages", hole=0.55,
                     color="author", color_discrete_map=COLORS, title="Share of messages")
        fig.update_traces(textinfo="percent")
        chart(fig)
    with st.expander("Full comparison table"):
        st.dataframe(
            table.rename(columns=lambda c: c.replace("_", " ").capitalize()),
            width="stretch",
        )

# ----------------------------------------------------------------------------- rhythm
with tab_rhythm:
    who = st.selectbox("Person", ["Everyone", *table.index], key="rhythm_person")
    scope = df if who == "Everyone" else df[df["author"] == who]
    grid = insights.rhythm(scope)
    fig = go.Figure(go.Heatmap(z=grid.values, x=[f"{h:02d}:00" for h in grid.columns], y=grid.index,
                               colorscale=[[0, "#F0FDFA"], [1, "#0F766E"]], hovertemplate="%{y} %{x}: %{z} messages<extra></extra>"))
    fig.update_layout(title="When messages are sent (weekday × hour)", yaxis_autorange="reversed")
    chart(fig, 380)
    left, right = st.columns(2)
    with left:
        by_hour = scope.groupby("hour").size().reindex(range(24), fill_value=0)
        chart(px.bar(x=[f"{h:02d}" for h in by_hour.index], y=by_hour.values, labels={"x": "hour", "y": "messages"},
                     title="By hour of day"), 300)
    with right:
        daily = scope.groupby("date").size()
        daily.index = pd.to_datetime(daily.index)
        daily = daily.asfreq("D", fill_value=0)
        fig = go.Figure()
        fig.add_bar(x=daily.index, y=daily.values, name="per day", marker_color="#99F6E4")
        fig.add_scatter(x=daily.index, y=daily.rolling(7, min_periods=1).mean(), name="7-day average", line_color="#0F766E")
        fig.update_layout(title="Daily messages")
        chart(fig, 300)

# ----------------------------------------------------------------------------- conversations
with tab_talk:
    st.caption(f"A conversation starts after {gap} minutes of silence. A reply is a message answering someone else.")
    left, right = st.columns([3, 2])
    with left:
        matrix = insights.reply_matrix(df)
        fig = go.Figure(go.Heatmap(z=matrix.values, x=matrix.columns, y=matrix.index, text=matrix.values,
                                   texttemplate="%{text}", colorscale=[[0, "#FFFBEB"], [1, "#D97706"]],
                                   hovertemplate="%{y} replied to %{x}: %{z} times<extra></extra>"))
        fig.update_layout(title="Who replies to whom", xaxis_title="replying to", yaxis_title="", yaxis_autorange="reversed")
        chart(fig, 400)
    with right:
        starts = table["conversations_started"].sort_values()
        fig = px.bar(x=starts.values, y=starts.index, orientation="h", color=starts.index, color_discrete_map=COLORS,
                     labels={"x": "conversations started", "y": ""}, title="Who starts conversations")
        fig.update_layout(showlegend=False)
        chart(fig, 400)
    replies = df[df["is_reply"] & (df["reply_minutes"] <= 24 * 60)].copy()
    replies["reply_minutes"] = replies["reply_minutes"].clip(lower=0.5)  # under a minute shows as 0.5 on the log scale
    if not replies.empty:
        fig = px.box(replies, x="author", y="reply_minutes", points=False, log_y=True,
                     color="author", color_discrete_map=COLORS, category_orders={"author": list(table.index)},
                     labels={"author": "", "reply_minutes": "minutes to reply (log scale)"}, title="How fast people reply")
        ticks = [0.5, 1, 2, 5, 10, 30, 60, 180, 600, 1440]
        fig.update_yaxes(tickvals=ticks, ticktext=["<1m", "1m", "2m", "5m", "10m", "30m", "1h", "3h", "10h", "24h"],
                         minor_showgrid=False)
        fig.update_layout(showlegend=False)
        chart(fig, 340)

# ----------------------------------------------------------------------------- language
with tab_words:
    who = st.selectbox("Person", ["Everyone", *table.index], key="words_person")
    author = None if who == "Everyone" else who
    left, mid, right = st.columns(3)
    with left:
        words = insights.top_words(df, author)
        if words.empty:
            st.info("Not enough text.")
        else:
            chart(px.bar(words.iloc[::-1], x="count", y="word", orientation="h", title="Top words"), 460)
    with mid:
        phrases = insights.top_phrases(df, author)
        if phrases.empty:
            st.info("No repeated phrases.")
        else:
            chart(px.bar(phrases.iloc[::-1], x="count", y="phrase", orientation="h", title="Repeated phrases"), 460)
    with right:
        emojis = insights.top_emojis(df, author)
        if emojis.empty:
            st.info("No emojis.")
        else:
            fig = px.bar(emojis.iloc[::-1], x="count", y="emoji", orientation="h", title="Top emojis")
            fig.update_yaxes(tickfont_size=20)
            chart(fig, 460)
    st.caption("Common filler words (the, and, hai, kya …) and links are left out.")

# ----------------------------------------------------------------------------- data
with tab_data:
    st.write(f"{len(df):,} messages in the selected period"
             + (f" · {parsed.skipped_lines} lines before the first message were ignored" if parsed.skipped_lines else ""))
    st.download_button("Download per-person stats (CSV)", table.to_csv().encode("utf-8"),
                       file_name="chatlens_people.csv", mime="text/csv")
    st.dataframe(df[["timestamp", "author", "kind", "text"]].tail(200), width="stretch", hide_index=True)
