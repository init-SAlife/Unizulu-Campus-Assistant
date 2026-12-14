"""Chat context (what a chat remembers) and chat titles."""

import re

from .config import CLAUDE_MODEL, client, extract_text


def new_context():
    # A fresh, empty conversation memory -- what every new chat starts with.
    return {"last_programme_code": None, "last_module_code": None, "history": [],
            "edition_id": None, "awaiting_edition": False, "pending_question": None,
            "pending_suggestion": None, "answered": []}

def complete_context(context):
    # Fills in any keys an older saved context is missing, so chats saved before a new key was
    # added still load cleanly.
    full = new_context()
    full.update(context or {})
    return full

def generate_session_title(exchanges, force=False):
    # Asks Claude for a short chat title, the way a chat app names a conversation. `exchanges`
    # is a list of (question
    transcript = "\n\n".join(
        f"Student: {q}\nAssistant: {(a or '')[:400]}" for q, a in exchanges if q
    )
    prompt = f"""Write a short title for this chat between a student and the
University of Zululand campus assistant, like the title a chat app shows in
its list of past chats.

Rules:
- 2 to 6 words, in the same language the student used
- describe what the student wants, e.g. "4BSC21 Elective Modules",
  "Checking 2023 Registration", "Prerequisites for 4CPS232"
- keep programme and module codes exactly as written (e.g. 4BSC21)
- no quotes, no ending punctuation, no emojis
- reply with the title ONLY
{"" if force else '''- if the chat so far is ONLY a greeting or small talk with no real
  question yet, reply with exactly: NONE'''}

Chat:
{transcript}"""
    try:
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=30,
            messages=[{"role": "user", "content": prompt}],
        )
        title = extract_text(response).strip().splitlines()[0] if extract_text(response).strip() else ""
        title = title.strip().strip("\"'`*#").strip().rstrip(".!?:;,")
        if title.upper() == "NONE":
            return None if not force else _fallback_title(exchanges)
        return title or _fallback_title(exchanges)
    except Exception as e:
        print(f"[title] could not generate a chat title: {e}")
        return _fallback_title(exchanges)

def _fallback_title(exchanges):
    first = next((q for q, a in exchanges if q), "New chat")
    first = re.sub(r"\s+", " ", first).strip()
    return first if len(first) <= 40 else first[:39].rsplit(" ", 1)[0] + "…"
