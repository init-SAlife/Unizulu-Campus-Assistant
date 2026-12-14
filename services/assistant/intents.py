"""Working out what a question is about: codes, keywords, names, Claude fallback."""

import re

from .config import CLAUDE_MODEL, _parse_json_reply, client, conn, extract_text


MODULE_CODE_PATTERN = re.compile(r"\b(\d[A-Z]{2,6}\d{3})\b")

PROGRAMME_CODE_PATTERN = re.compile(r"\b(4[A-Z]{2,4}\d{2})\b")

# What the assistant currently covers. Update this one line when more handbooks are added.
SUPPORTED_SCOPE = ("Faculty of Science, Agriculture and Engineering mainstream BSc "
                   "programmes (4BSC01 to 4BSC37)")

INTENT_KEYWORDS = {
    "module_count": ["how many modules", "number of modules"],
    "list_electives": ["elective", "electives", "choose", "choice"],
    "list_modules": ["modules", "subjects", "courses"],
    "prerequisites": ["prerequisite", "prerequisites", "prereq", "need before", "require", "can i register", "failed"],
    "credits_total": ["total credits", "graduate", "credits to graduate"],
    "majors_compulsory": ["compulsory", "major", "majors"],
    "programme_lookup": ["stand for", "full name", "what is the name of the programme"],
    "list_by_type": ["mainstream", "augmented", "foundation programmes"],
    # deliberately avoids "require"/"requirement" alone (collides with prerequisites) and
    # "major"/"majors" alone (collides with majors_compulsory)
    "admission_requirements": [
        "admission requirement", "admission requirements",
        "entry requirement", "entry requirements",
        "requirements to get into", "requirements to enter",
        "matric requirements", "matric points", "nsc points",
        "what marks do i need", "what percentage do i need",
    ],
    # distinct from "prerequisites" ("what do I need before registering")
    "failure_impact": [
        "will it add a year", "add a year to my degree", "add a year to my studies",
        "delay my degree", "delay my studies",
        "what happens if i fail", "if i fail this module", "if i fail that module",
        "how many modules will it block", "how many modules would it block",
        "block me from registering",
    ],
}

# "modules" alone (list_modules' keyword) is too generic and wins the match even for questions
# like "which modules will be blocked if I fail X"
FAIL_WORDS = ["fail", "failed", "failing"]

CONSEQUENCE_WORDS = ["block", "blocked", "blocking", "add a year", "delay", "affect", "impact"]

def is_failure_impact_question(question):
    q = question.lower()
    has_fail = any(keyword_in_text(w, q) for w in FAIL_WORDS)
    has_consequence = any(keyword_in_text(w, q) for w in CONSEQUENCE_WORDS)
    return has_fail and has_consequence

# same collision problem as failure_impact: "which modules are registered" or "check my
# registration" both naturally contain "modules"/"registered"
REGISTRATION_CHECK_PHRASES = [
    "verify my registration", "verify my proof of registration",
    "validate my registration", "validate my proof of registration",
    "check my registration", "is my registration correct",
    "registration correct", "registration valid",
    "registration check", "check registration", "do a registration check",
    "which modules are registered", "what modules are registered",
    "modules registered in", "modules i uploaded", "modules i registered for",
    "check the document i uploaded", "check what i uploaded",
]

def is_registration_check_question(question):
    q = question.lower()
    return any(keyword_in_text(p, q) for p in REGISTRATION_CHECK_PHRASES)

# Personal questions answered from the student's OWN academic record (plus the handbook).
PERSONAL_MODULE_PHRASES = [
    "should i", "should i be doing", "should i take", "should i register",
    "can i register", "can i take", "can i do", "am i allowed", "am i eligible",
    "eligible", "do i qualify", "do i need to do", "do i need to take",
    "based on my", "my academic record", "my record", "my results", "my result",
    "my marks", "my mark", "did i pass", "have i passed", "did i fail",
    "have i failed", "what did i get", "how did i do",
]

PROGRESS_PHRASES = [
    "what have i passed", "which modules have i passed", "modules i passed",
    "modules i have passed", "modules have i passed",
    "what have i failed", "which modules have i failed", "modules i failed",
    "modules i have failed", "modules have i failed",
    "what do i still need", "what's left", "whats left", "what is left",
    "still need to pass", "still need to complete", "still need to do",
    "outstanding modules", "my progress", "my results", "my marks",
    "my academic record", "how far am i", "credits have i", "credits do i have",
    "how many credits have i", "am i on track",
]

def is_personal_module_question(question):
    q = question.lower()
    return any(keyword_in_text(p, q) for p in PERSONAL_MODULE_PHRASES)

def is_progress_question(question):
    q = question.lower()
    return any(keyword_in_text(p, q) for p in PROGRESS_PHRASES)

def get_programme_names():
    # Every programme code in any edition.
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT programme_code FROM programme_modules")
    codes = [r[0] for r in cur.fetchall()]
    cur.close()
    return codes

def match_programme_code(question, known_codes):
    m = PROGRAMME_CODE_PATTERN.search(question.upper())
    if m and m.group(1) in known_codes:
        return m.group(1)
    return None

def unsupported_programme_code(question, known_codes):
    # A programme code the student typed that isn't in our handbooks (e.g. 4BA01 or 4BSC40).
    m = PROGRAMME_CODE_PATTERN.search(question.upper())
    if m and m.group(1) not in known_codes:
        return m.group(1)
    return None

def match_module_code(question):
    m = MODULE_CODE_PATTERN.search(question.upper())
    return m.group(1) if m else None

def keyword_in_text(keyword, text):
    # word-boundary match, not plain substring -- "require" must not match inside "requirements"
    return re.search(r"\b" + re.escape(keyword) + r"\b", text) is not None

def detect_intent_keywords(question):
    q = question.lower()
    for intent, words in INTENT_KEYWORDS.items():
        if any(keyword_in_text(w, q) for w in words):
            return intent
    return None

PROGRAMME_TYPE_KEYWORDS = {
    "mainstream": "Mainstream",
    "augmented": "Augmented",
    "foundation": "Foundation",
}

def match_programme_type_keyword(question):
    q = question.lower()
    for word, ptype in PROGRAMME_TYPE_KEYWORDS.items():
        if keyword_in_text(word, q):
            return ptype
    return None

def build_name_phrase(question, skip_words):
    words = [w.strip(".,?!") for w in question.lower().split()]
    kept = [w for w in words if w and (w == "and" or w not in STOPWORDS) and w not in skip_words]
    return " ".join(SYNONYMS.get(w, w) for w in kept)

def prefer_mainstream(candidate_codes, ptype_by_code):
    types = {ptype_by_code[c] for c in candidate_codes}
    if "Mainstream" in types and len(candidate_codes) == len(types):
        mainstream = [c for c in candidate_codes if ptype_by_code[c] == "Mainstream"]
        if len(mainstream) == 1:
            return mainstream[0]
    return None

def _unique(codes):
    # Order-preserving de-duplication -- the same programme/module code appears once per
    # handbook edition, and must count as ONE match.
    seen, out = set(), []
    for c in codes:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out

def match_programme_by_name(question, edition_id=None):
    # Resolves a spoken programme name to its code.
    ptype = match_programme_type_keyword(question)
    skip_words = set(PROGRAMME_TYPE_KEYWORDS) | {w for words in INTENT_KEYWORDS.values() for w in words}

    sql = "SELECT DISTINCT programme_code, programme_name, programme_type FROM programme_info WHERE TRUE"
    params = []
    if ptype:
        sql += " AND programme_type = %s"
        params.append(ptype)
    if edition_id is not None:
        sql += " AND handbook_edition_id = %s"
        params.append(edition_id)
    cur = conn.cursor()
    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    ptype_by_code = {code: t for code, name, t in rows}

    # exact full-name match beats a partial one -- "mathematics and statistics" should resolve
    # straight to the programme with that EXACT name
    phrase = build_name_phrase(question, skip_words)
    if phrase:
        exact_matches = _unique(code for code, name, t in rows if phrase == name.lower())
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(exact_matches) > 1 and not ptype:
            default = prefer_mainstream(exact_matches, ptype_by_code)
            if default:
                return default

    # try an exact, word-order-preserving phrase match first
    if phrase:
        phrase_matches = _unique(code for code, name, t in rows if phrase in name.lower())
        if len(phrase_matches) == 1:
            return phrase_matches[0]
        if len(phrase_matches) > 1 and not ptype:
            default = prefer_mainstream(phrase_matches, ptype_by_code)
            if default:
                return default

    # fall back to scored keyword matching -- more tolerant of extra
    # unrelated words in the question, at the cost of ignoring word order
    keywords = [kw for kw in extract_keywords(question) if kw not in skip_words]
    if not keywords:
        return None

    best_by_code = {}
    for code, name, t in rows:
        name_lower = name.lower()
        score = sum(1 for kw in keywords if kw in name_lower)
        if score > best_by_code.get(code, 0):
            best_by_code[code] = score
    scored = [(score, code) for code, score in best_by_code.items()]

    if not scored:
        return None

    scored.sort(reverse=True)
    top_score = scored[0][0]

    # require at least 2 matching words when there's more than one keyword
    # to match against one stray word matching is too weak a signal
    threshold = 1 if len(keywords) == 1 else 2
    if top_score < threshold:
        return None

    # if more than one programme ties for the top score, it's genuinely ambiguous - don't guess
    tied = [code for score, code in scored if score == top_score]
    if len(tied) > 1:
        if not ptype:
            default = prefer_mainstream(tied, ptype_by_code)
            if default:
                return default
        return None

    return tied[0]

def match_module_by_name(question, edition_id=None):
    # Resolves a spoken module name to its code, using the chosen edition's names when one is
    # set, otherwise every edition's.
    q = question.lower()

    cur = conn.cursor()
    if edition_id is not None:
        cur.execute("SELECT DISTINCT module_code, module_name FROM modules WHERE handbook_edition_id = %s",
                    (edition_id,))
    else:
        cur.execute("SELECT DISTINCT module_code, module_name FROM modules")
    rows = cur.fetchall()
    cur.close()

    # module questions are usually long, wordy sentences with the module name embedded somewhere
    # inside
    matches = [(code, name) for code, name in rows if name.lower() in q]
    if not matches:
        return None
    if len(_unique(code for code, name in matches)) == 1:
        return matches[0][0]

    # if multiple module names match (e.g. one name is itself a substring
    # of another), prefer the longest/most specific match
    max_len = max(len(name) for code, name in matches)
    longest = _unique(code for code, name in matches if len(name) == max_len)
    if len(longest) == 1:
        return longest[0]

    return None

def classify_with_claude(question, known_codes, context=None):
    context = context or {}
    last_programme = context.get("last_programme_code")
    last_module = context.get("last_module_code")

    continuity_note = ""
    if last_programme or last_module:
        parts = []
        if last_programme:
            parts.append(f"programme {last_programme}")
        if last_module:
            parts.append(f"module {last_module}")
        continuity_note = (
            f"\nThe student was just discussing {' and '.join(parts)}. "
            "If this message is a vague follow-up (e.g. \"tell me more\", "
            "\"what about this module/programme/course\") without a new "
            "code or name of its own, assume it continues that same topic "
            "-- don't treat loose wording like \"module\" literally if the "
            "conversation so far has clearly been about a programme, or "
            "vice versa.\n"
        )

    prompt = f"""Classify this message to a UNIZULU campus assistant chatbot.

Known programme codes: {', '.join(known_codes)}
{continuity_note}
Message: "{question}"

A code like 4BSC21 can be either a PROGRAMME code or, structurally, look
like a module code. Use the wording to decide: if the question refers to
"the programme", asks its name/faculty/duration/admission requirements,
or the code is one of the known programme codes above, treat it as a
programme_code. Only treat a code as a module_code if the question is
clearly about one specific module (credits, prerequisites, etc).

If the message is a greeting, small talk, or not a real question about
UNIZULU (e.g. "hi", "thanks", "how are you"), use intent "casual".

Use "programme_lookup" ONLY when the message asks specifically for a
programme's official name, code, or stream type (Mainstream/Augmented/
Foundation) -- that is all the data this intent has access to.

Use these intents for questions about a programme's modules/curriculum,
answered from structured module data:
- "list_modules": the full list of modules in a programme
- "list_electives": only the elective modules in a programme
- "majors_compulsory": only the major/compulsory modules in a programme
- "credits_total": total credits needed to graduate from a programme
- "module_count": how many modules a student takes to graduate
- "prerequisites" or "module_lookup": facts about one specific module
  (credits, NQF level, prerequisites, co-requisites)

Use "admission_requirements" when the question is about what's needed to
GET INTO a programme -- matric subjects, percentages/levels, NSC points,
degree endorsement. This is different from "prerequisites", which is
about registering for one specific MODULE, not admission to a programme.

Use "failure_impact" when the question asks about the CONSEQUENCE of
failing a specific module the student already names -- will it delay
their degree, add a year, or block them from other modules. This needs
BOTH a programme_code and a module_code. This is different from
"prerequisites", which is about what's needed BEFORE registering for a
module, not what happens AFTER failing one.

Use "module_eligibility" when the student asks about THEIR OWN situation
with one specific module, using their results -- e.g. "should I be doing
4CPS232", "can I register for X based on my results", "did I pass X",
"what did I get for X". Needs a module_code.

Use "academic_progress" when the student asks about their OWN results or
progress overall -- e.g. "what have I passed/failed", "what do I still
need to complete", "how many credits have I passed". No module_code needed.

Use "registration_check" when the student wants their proof of
registration (or academic record) checked, verified, or validated against
their programme's curriculum -- e.g. "can you verify my registration",
"is my registration correct", "which modules are registered in the
document I uploaded". This does not require a module_code, and the
programme_code may be unknown at this point (it can come from the
uploaded document itself instead).

If the message asks for a list of programmes by type (mainstream,
augmented, foundation), use "list_by_type" and put the type
("Mainstream", "Augmented", or "Foundation") in programme_type.

Respond with ONLY a JSON object, no other text:
{{"intent": "casual" | "list_modules" | "list_electives" | "module_lookup" | "prerequisites" | "credits_total" | "module_count" | "majors_compulsory" | "programme_lookup" | "list_by_type" | "admission_requirements" | "failure_impact" | "registration_check" | "module_eligibility" | "academic_progress" | "unknown",
  "programme_code": "<code from the list above, or null>",
  "module_code": "<a module code if the question is about one specific module, or null>",
  "programme_type": "<Mainstream, Augmented, or Foundation, or null>"}}"""

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=500,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = extract_text(response)
    try:
        # same tolerant reader as document extraction: copes with ```json
        # fences or a sentence before/after the JSON object
        result = _parse_json_reply(raw)
    except (ValueError, IndexError) as e:
        print(f"[warning] classify_with_claude failed to parse a response for: {question!r} "
              f"({e}; reply started with {raw[:80]!r})")
        return {"intent": "unknown", "programme_code": None, "module_code": None, "programme_type": None}
    if not isinstance(result, dict):
        return {"intent": "unknown", "programme_code": None, "module_code": None, "programme_type": None}

    # Claude can guess/invent a code for something it doesn't actually have -- only trust values
    # that are real
    module_code = result.get("module_code")
    if module_code and not MODULE_CODE_PATTERN.match(module_code.upper()):
        result["module_code"] = None
    programme_code = result.get("programme_code")
    if programme_code and programme_code.upper() not in known_codes:
        result["programme_code"] = None

    return result

def detect_intent(question, known_codes, context=None):
    context = context or {}
    module_code = match_module_code(question)
    module_named_explicitly = False
    if not module_code:
        # a spoken name ("Real Analysis") won't match the code regex
        # above -- try resolving it against the real modules table
        name_match = match_module_by_name(question, context.get("edition_id"))
        if name_match:
            module_code = name_match
            module_named_explicitly = True

    programme_code = match_programme_code(question, known_codes)
    if not programme_code:
        # a spoken name ("computer science and mathematics") won't match the code regex above
        programme_code = match_programme_by_name(question, context.get("edition_id"))

    intent = detect_intent_keywords(question)

    # the combination check overrides a generic "modules" match -- e.g.
    if is_failure_impact_question(question):
        intent = "failure_impact"

    # same reasoning: "which modules are registered" / "check my registration" would otherwise
    # be caught by list_modules or prerequisites' generic keywords
    if is_registration_check_question(question):
        intent = "registration_check"

    # the student asking about THEIR OWN situation -- answered from their academic record, not
    # just the handbook.
    if intent not in ("failure_impact", "registration_check"):
        if module_code and is_personal_module_question(question):
            intent = "module_eligibility"
        elif not module_code and is_progress_question(question):
            intent = "academic_progress"

    # a code shaped like "4BSC21" can be a module code or a programme code -- only guess
    # module_lookup when programme_code didn't also match
    if module_code and not intent and not programme_code:
        intent = "module_lookup"

    # a generic word like "modules" can win the keyword match even when the question actually
    # names one specific module by name
    if module_named_explicitly and intent == "list_modules":
        intent = "module_lookup"

    if intent == "list_by_type":
        return {"intent": intent, "programme_code": None, "module_code": None,
                "programme_type": match_programme_type_keyword(question)}

    if intent and (module_code or programme_code or intent in ("registration_check", "academic_progress")):
        result = {"intent": intent, "programme_code": programme_code,
                  "module_code": module_code, "programme_type": None}
    else:
        result = classify_with_claude(question, known_codes, context)
        if not result.get("programme_code"):
            result["programme_code"] = programme_code
        if not result.get("module_code"):
            result["module_code"] = module_code

    # if this question genuinely didn't resolve a code on its own, fall back to whatever was
    # last discussed
    if not result.get("programme_code"):
        result["programme_code"] = context.get("last_programme_code")
    if not result.get("module_code"):
        result["module_code"] = context.get("last_module_code")

    return result

STOPWORDS = {
    "what", "are", "is", "the", "for", "of", "in", "to", "a", "an", "and",
    "do", "does", "i", "need", "modules", "module", "requirements",
    "requirement", "admission", "programme", "program", "course", "degree",
    "year", "years", "will", "can", "you", "tell", "me", "about", "on",
    "with", "my", "please",
}

SYNONYMS = {
    "maths": "mathematics",
    "math": "mathematics",
    "cs": "computer science",
    "it": "information technology",
    "stats": "statistics",
    "bio": "biology",
    "chem": "chemistry",
    "phys": "physics",
    "geo": "geography",
}

def extract_keywords(question):
    words = [w.strip(".,?!") for w in question.lower().split()]
    keywords = [w for w in words if w and w not in STOPWORDS]
    return [SYNONYMS.get(kw, kw) for kw in keywords]
