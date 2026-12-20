"""Generate sample_chat.txt: a fictional study-group chat (made-up people) for demos and tests.

The group chats in bursts of conversation, and each person has a style, so every view in
the app has something to show: Asha starts most conversations and loves emojis, Ravi
replies fast, Meera writes long messages, and Kabir is a night owl who shares links.
"""

import datetime as dt
import random
from pathlib import Path

random.seed(2025)

PEOPLE = {
    "Asha": {"weight": 3, "reply_minutes": (1, 6),
             "lines": ["Morning all ☀️", "Who's free for a library session today? 📚", "Done with the ML assignment 🎉🎉",
                       "Let's meet at the canteen at 5 😄", "Great work team 🔥", "Reminder: viva on Monday 😬",
                       "Sending the notes now 📎", "Thank you so much 🙏"]},
    "Ravi": {"weight": 3, "reply_minutes": (0, 2),
             "lines": ["On it", "Count me in", "Yes", "Sounds good 👍", "Sharing my screen in 2 min",
                       "Kal class hai kya?", "Haan, 10 baje", "Which chapter?"]},
    "Meera": {"weight": 2, "reply_minutes": (4, 20),
              "lines": ["I went through the gradient descent chapter again and I think the learning rate example "
                        "in the notes has a small mistake in the second step, can someone check?",
                        "For the project demo we should show the data cleaning first, then the model, and keep the "
                        "dashboard for the end because that is what people remember",
                        "I made a summary of chapters 3 to 5 with all the formulas, it should help for the exam",
                        "The project demo went really well, the panel liked the confusion matrix part"]},
    "Kabir": {"weight": 2, "reply_minutes": (2, 30),
              "lines": ["Check this https://scikit-learn.org/stable/user_guide.html",
                        "Good explainer https://www.youtube.com/watch?v=aircAruvnKk", "<Media omitted>",
                        "Still awake, finishing the report", "Anyone up?", "Haha 😂", "This message was deleted"]},
}
STARTER_WEIGHTS = {"Asha": 5, "Ravi": 2, "Meera": 2, "Kabir": 2}


def session_start(day: dt.date, night_owl: bool) -> dt.datetime:
    hour = random.choice([0, 1, 2, 23]) if night_owl else random.choice([8, 9, 13, 17, 18, 19, 20, 21])
    return dt.datetime.combine(day, dt.time(hour, random.randint(0, 59)))


out = [
    "06/01/2025, 08:10 - Messages and calls are end-to-end encrypted. Only people in this chat can read, "
    "listen to, or share them.",
    '06/01/2025, 08:12 - Asha created group "ML Study Group"',
    "06/01/2025, 08:12 - Asha added Ravi, Meera and Kabir",
]
day = dt.date(2025, 1, 6)
while day <= dt.date(2025, 3, 30):
    if day.weekday() == 6 and random.random() < 0.6:  # quiet Sundays
        day += dt.timedelta(days=1)
        continue
    for _ in range(random.choice([1, 1, 2, 3])):
        starter = random.choices(list(STARTER_WEIGHTS), weights=STARTER_WEIGHTS.values())[0]
        night = starter == "Kabir" and random.random() < 0.7
        t = session_start(day, night)
        author = starter
        for i in range(random.randint(3, 14)):
            text = random.choice(PEOPLE[author]["lines"])
            if i and random.random() < 0.04:
                text += " <This message was edited>"
            out.append(f"{t:%d/%m/%Y, %H:%M} - {author}: {text}")
            others = [p for p in PEOPLE if p != author]
            nxt = random.choices(others, weights=[PEOPLE[p]["weight"] for p in others])[0]
            if random.random() < 0.2:
                nxt = author  # a follow-up message from the same person
            low, high = PEOPLE[nxt]["reply_minutes"]
            t += dt.timedelta(minutes=random.randint(low, high))
            author = nxt
    day += dt.timedelta(days=1)

out.append("30/03/2025, 22:15 - Ravi left")
path = Path(__file__).resolve().parent.parent / "sample_chat.txt"
path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
print(f"Wrote {len(out)} lines to {path.name}")
