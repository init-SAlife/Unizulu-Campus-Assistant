"""Handbook editions: listing them, finding one in a message, switching."""

import re

from .config import conn
from .intents import keyword_in_text


# Handbook editions.

HANDBOOK_WORDS = ["handbook", "prospectus", "edition", "rule book", "rulebook"]

ASK_CURRENT_EDITION_PHRASES = [
    "which handbook are you using", "what handbook are you using",
    "which handbook am i using", "what handbook am i using",
    "which handbook is this", "what handbook is this",
    "current handbook", "which edition are you using",
]

SWITCH_EDITION_PHRASES = [
    "switch handbook", "switch the handbook", "switch to another handbook",
    "change handbook", "change the handbook", "change handbooks",
    "different handbook", "another handbook", "other handbook",
    "switch edition", "change edition", "change the edition",
]

YEAR_PATTERN = re.compile(r"\b((?:19|20)\d{2})\b")

# "in 2023", "for 2023", "under the 2023", "2023 one" -- a year used as a
# choice rather than a year mentioned in passing
YEAR_AS_CHOICE_PATTERN = re.compile(
    r"\b(?:in|for|under|from|of|using|use|per|according to)\s+(?:the\s+)?((?:19|20)\d{2})\b"
    r"|\b((?:19|20)\d{2})\s+(?:one|version)\b"
)

class EditionRequiredError(ValueError):
    # Raised when a handbook query is attempted without an edition -- a programming error, never
    # something to paper over with a default.
    pass

def require_edition(edition_id):
    if edition_id is None:
        raise EditionRequiredError(
            "A handbook_edition_id is required for every handbook query."
        )
    return int(edition_id)

def get_handbook_editions():
    # Every edition in handbook_editions, newest first, as dicts.
    cur = conn.cursor()
    cur.execute("SELECT id, year, label FROM handbook_editions ORDER BY year DESC, id DESC")
    rows = cur.fetchall()
    cur.close()
    return [{"id": i, "year": y, "label": l} for i, y, l in rows]

def get_edition(edition_id):
    if edition_id is None:
        return None
    for e in get_handbook_editions():
        if e["id"] == int(edition_id):
            return e
    return None

def get_valid_edition_id(context):
    # The conversation's chosen edition, if it still exists in the database.
    edition = get_edition(context.get("edition_id"))
    if edition:
        return edition["id"]
    editions = get_handbook_editions()
    if len(editions) == 1:
        context["edition_id"] = editions[0]["id"]
        return editions[0]["id"]
    context["edition_id"] = None
    return None

def edition_display(edition):
    return f"the {edition['year']} handbook ({edition['label']})"

def build_edition_question(editions=None):
    editions = editions or get_handbook_editions()
    options = "\n".join(f"- {e['year']}: {e['label']}" for e in editions)
    return (
        "Which handbook should I use for this? The rules can differ between "
        "handbooks, so I want to answer from the right one. I have:\n"
        f"{options}\n"
        "Just reply with the year (for example, "
        f"\"{editions[0]['year']}\"). I'll keep using it for the rest of our "
        "chat until you ask me to switch."
    )

def _strip_edition_words(text):
    # What's left of a message once the year, handbook words and filler are removed
    t = YEAR_PATTERN.sub(" ", text.lower())
    for w in HANDBOOK_WORDS:
        t = re.sub(r"\b" + re.escape(w) + r"s?\b", " ", t)
    filler = {"the", "use", "using", "one", "please", "lets", "let's", "go", "with",
              "i", "want", "would", "like", "to", "switch", "change", "a", "an",
              "for", "in", "under", "that", "this", "ok", "okay", "yes", "version",
              "me", "can", "you", "we", "us", "it", "is", "of", "from", "on", "and"}
    words = [w.strip(".,!?'\"") for w in t.split()]
    return [w for w in words if w and w not in filler]

def find_edition_in_message(question, awaiting_edition=False):
    # Looks for a handbook-edition choice in a message.
    q = question.lower()
    years = [int(y) for y in YEAR_PATTERN.findall(q)]
    if not years:
        return None, None

    has_handbook_word = any(keyword_in_text(w, q) or keyword_in_text(w + "s", q) for w in HANDBOOK_WORDS)
    choice_years = [int(a or b) for a, b in YEAR_AS_CHOICE_PATTERN.findall(q)]
    pure_choice = not _strip_edition_words(question)

    if not (awaiting_edition or has_handbook_word or choice_years or pure_choice):
        return None, None

    by_year = {e["year"]: e for e in get_handbook_editions()}
    candidates = choice_years or years
    for y in candidates:
        if y in by_year:
            return "found", by_year[y]
    # a year that isn't a handbook we have: only say so when the student is
    # clearly naming a handbook -- "I failed it in 2024" is not a handbook choice
    if awaiting_edition or has_handbook_word or pure_choice:
        return "unknown", candidates[0]
    return None, None

def is_pure_edition_choice(question):
    return not _strip_edition_words(question)

def is_ask_current_edition(question):
    q = question.lower()
    return any(keyword_in_text(p, q) for p in ASK_CURRENT_EDITION_PHRASES)

def is_switch_edition_request(question):
    q = question.lower()
    return any(keyword_in_text(p, q) for p in SWITCH_EDITION_PHRASES)
