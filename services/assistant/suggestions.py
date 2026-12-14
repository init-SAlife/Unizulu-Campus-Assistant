"""Follow-up suggestions and yes/no replies."""

from .handbook_queries import get_module_by_code, get_programme_by_code
from .documents import get_cached_document


# Follow-up suggestion: after every real data answer, ONE next question is suggested.

SUGGESTION_QUESTIONS = {
    "list_modules": "What are all the modules in {prog}?",
    "list_electives": "What are the elective modules for {prog}?",
    "majors_compulsory": "What are the major and compulsory modules for {prog}?",
    "credits_total": "How many credits do I need to graduate from {prog}?",
    "module_count": "How many modules do I take to complete {prog}?",
    "admission_requirements": "What are the admission requirements for {prog}?",
    "programme_lookup": "Tell me about {prog} (faculty, department and duration).",
    "module_lookup": "What are the details and prerequisites for {mod}?",
    "failure_impact": "Which modules in {prog} would be blocked if I fail {mod}?",
    "module_eligibility": "Based on my academic record, should I be doing {mod}?",
    "academic_progress": "Based on my academic record, what do I still need to complete in {prog}?",
}

SUGGESTION_OFFERS = {
    "list_modules": "Would you like to see all the modules in {prog}?",
    "list_electives": "Would you like to see the elective modules for {prog}?",
    "majors_compulsory": "Would you like to see the major and compulsory modules for {prog}?",
    "credits_total": "Would you like to know how many credits you need to graduate from {prog}?",
    "module_count": "Would you like to know how many modules you take to complete {prog}?",
    "admission_requirements": "Would you like to see the admission requirements for {prog}?",
    "programme_lookup": "Would you like an overview of {prog}, such as its faculty and duration?",
    "module_lookup": "Would you like to see the details and prerequisites for {mod}?",
    "failure_impact": "Would you like to know which modules in {prog} would be blocked if you fail {mod}?",
    "module_eligibility": "Would you like me to check your academic record to see whether you can register for {mod}?",
    "academic_progress": "Would you like me to check your academic record to see what you still need to complete in {prog}?",
}

# for each answered intent: candidate next intents, in order of preference
NEXT_SUGGESTIONS = {
    "list_modules": ["list_electives", "credits_total", "admission_requirements"],
    "list_electives": ["majors_compulsory", "credits_total", "list_modules"],
    "majors_compulsory": ["list_electives", "credits_total", "list_modules"],
    "credits_total": ["module_count", "list_modules", "list_electives"],
    "module_count": ["credits_total", "list_modules", "list_electives"],
    "admission_requirements": ["list_modules", "programme_lookup", "credits_total"],
    "programme_lookup": ["admission_requirements", "list_modules", "credits_total"],
    "module_lookup": ["module_eligibility", "failure_impact", "list_modules"],
    "prerequisites": ["module_eligibility", "failure_impact", "list_modules"],
    "failure_impact": ["module_eligibility", "module_lookup", "list_modules"],
    "registration_check": ["academic_progress", "module_lookup", "list_electives", "credits_total"],
    "module_eligibility": ["academic_progress", "failure_impact", "list_electives"],
    "academic_progress": ["list_electives", "credits_total", "list_modules"],
    "list_by_type": [],
}

YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "please", "definitely",
             "absolutely", "certainly", "y", "ya", "yebo"}

NO_WORDS = {"no", "nope", "nah", "n", "cha"}

YES_NO_FILLER = {"please", "thanks", "thank", "you", "go", "ahead", "do", "it", "that",
                 "sounds", "good", "great", "fine", "why", "not", "of", "course", "i",
                 "would", "like", "want", "to", "that's", "thats", "alright", "all",
                 "right", "now", "maybe", "later", "im", "i'm", "good", "okay", "ok"}

def classify_yes_no(message):
    # 'yes' / 'no' only for short, pure replies ("yes please", "no thanks", "sure, go ahead").
    words = [w.strip(".,!?'\"") for w in message.lower().split()]
    words = [w for w in words if w]
    if not words or len(words) > 6:
        return None
    if "not" in words and ("now" in words or "really" in words):  # "not now"
        return "no" if all(w in YES_NO_FILLER | NO_WORDS | {"really"} for w in words) else None
    if words[0] in NO_WORDS or (words[:2] == ["no", "thanks"]):
        if all(w in NO_WORDS | YES_NO_FILLER for w in words):
            return "no"
        return None
    if any(w in YES_WORDS for w in words) and all(w in YES_WORDS | YES_NO_FILLER for w in words):
        return "yes"
    return None

def get_programme_label(programme_code, edition_id):
    row = get_programme_by_code(programme_code, edition_id=edition_id)
    return f"{programme_code} ({row[1]})" if row else programme_code

def get_module_label(module_code, edition_id):
    row = get_module_by_code(module_code, edition_id=edition_id)
    return f"{module_code} ({row[1]})" if row else module_code

MODULE_ONLY_INTENTS = {"module_lookup", "prerequisites"}

MODULE_AND_PROGRAMME_INTENTS = {"failure_impact", "module_eligibility"}

PERSONAL_INTENTS = {"module_eligibility", "academic_progress"}

def answered_key(intent, programme_code, module_code, edition_id):
    # One key per distinct answer, so the same answer is never suggested twice.
    if intent == "prerequisites":
        intent = "module_lookup"  # same data as module_lookup
    prog = None if intent in MODULE_ONLY_INTENTS else programme_code
    mod = module_code if (intent in MODULE_ONLY_INTENTS or intent in MODULE_AND_PROGRAMME_INTENTS) else None
    return (intent, prog, mod, edition_id)

def pick_suggestion(intent, programme_code, module_code, edition_id, context, extra=None):
    # Chooses ONE follow-up for what was just answered, skipping anything already answered in
    # this conversation, anything that lacks the codes it needs
    extra = extra or {}
    answered = {tuple(a) for a in context.get("answered", [])}
    has_record = bool(get_cached_document(context, "academic_record"))
    for nxt in NEXT_SUGGESTIONS.get(intent, []):
        prog, mod = programme_code, module_code
        if intent == "registration_check" and nxt == "module_lookup":
            mod = extra.get("first_missing_module")
        if nxt in PERSONAL_INTENTS and not has_record:
            continue
        if nxt in MODULE_ONLY_INTENTS and not mod:
            continue
        if nxt in MODULE_AND_PROGRAMME_INTENTS and not (prog and mod):
            continue
        if nxt not in MODULE_ONLY_INTENTS and not prog:
            continue
        key = answered_key(nxt, prog, mod, edition_id)
        if key in answered:
            continue
        prog_label = get_programme_label(prog, edition_id) if prog else ""
        mod_label = get_module_label(mod, edition_id) if mod else ""
        return {
            "intent": nxt,
            "programme_code": key[1],
            "module_code": key[2],
            "edition_id": edition_id,
            "question": SUGGESTION_QUESTIONS[nxt].format(prog=prog, mod=mod),
            "offer": SUGGESTION_OFFERS[nxt].format(prog=prog_label, mod=mod_label),
        }
    return None

def remember_answered(context, intent, programme_code, module_code, edition_id):
    answered = context.get("answered", [])
    answered.append(list(answered_key(intent, programme_code, module_code, edition_id)))
    context["answered"] = answered[-40:]
