"""UNIZULU Campus AI Assistant: answers a question and remembers the chat.

The building blocks live in services/assistant/ (see docs/architecture.md).
Every name that used to be in this file can still be used as Chatbot.<name>.
"""
import os
import json
from dotenv import load_dotenv

env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")

load_dotenv(dotenv_path=env_path)

if __package__ in (None, ""):
    # run directly (python services/Chatbot.py): make the project root importable
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Everything below is re-exported so the rest of the app can keep using Chatbot.<name>.
from services.assistant.config import (  # noqa: E402,F401
    CLAUDE_MODEL,
    DB_CONFIG,
    FOCUSED_HISTORY_LIMIT,
    HISTORY_LIMIT,
    _ReconnectingConnection,
    _parse_json_reply,
    client,
    conn,
    extract_text,
)
from services.assistant.editions import (  # noqa: E402,F401
    ASK_CURRENT_EDITION_PHRASES,
    EditionRequiredError,
    HANDBOOK_WORDS,
    SWITCH_EDITION_PHRASES,
    YEAR_AS_CHOICE_PATTERN,
    YEAR_PATTERN,
    _strip_edition_words,
    build_edition_question,
    edition_display,
    find_edition_in_message,
    get_edition,
    get_handbook_editions,
    get_valid_edition_id,
    is_ask_current_edition,
    is_pure_edition_choice,
    is_switch_edition_request,
    require_edition,
)
from services.assistant.intents import (  # noqa: E402,F401
    CONSEQUENCE_WORDS,
    FAIL_WORDS,
    INTENT_KEYWORDS,
    MODULE_CODE_PATTERN,
    PERSONAL_MODULE_PHRASES,
    PROGRAMME_CODE_PATTERN,
    PROGRAMME_TYPE_KEYWORDS,
    PROGRESS_PHRASES,
    REGISTRATION_CHECK_PHRASES,
    STOPWORDS,
    SUPPORTED_SCOPE,
    SYNONYMS,
    _unique,
    build_name_phrase,
    classify_with_claude,
    detect_intent,
    detect_intent_keywords,
    extract_keywords,
    get_programme_names,
    is_failure_impact_question,
    is_personal_module_question,
    is_progress_question,
    is_registration_check_question,
    keyword_in_text,
    match_module_by_name,
    match_module_code,
    match_programme_by_name,
    match_programme_code,
    match_programme_type_keyword,
    prefer_mainstream,
    unsupported_programme_code,
)
from services.assistant.handbook_queries import (  # noqa: E402,F401
    get_admission_requirements,
    get_all_known_module_codes,
    get_credits_total,
    get_elective_group_options,
    get_electives_for_programme,
    get_majors_compulsory_for_programme,
    get_minimum_credits_for_admission,
    get_module_by_code,
    get_module_count_data,
    get_module_info_in_programme,
    get_modules_for_programme,
    get_programme_by_code,
    get_programme_curriculum,
    get_programmes_by_type,
)
from services.assistant.registration import (  # noqa: E402,F401
    check_full_registration,
    check_registration_from_context,
    check_year_completeness,
    get_effective_years_for_modules,
    get_expected_modules_for_year,
    group_registered_modules_by_year,
    resolve_missing_against_academic_record,
)
from services.assistant.student_record import (  # noqa: E402,F401
    _norm_code,
    check_academic_progress,
    check_module_eligibility,
    check_module_failure_impact,
    count_elective_group_alternatives,
    get_academic_history,
    get_modules_blocked_by,
    get_registered_now,
    module_status,
    resolve_personal_programme,
)
from services.assistant.documents import (  # noqa: E402,F401
    ACADEMIC_RECORD_EXTRACTION_PROMPT,
    AR_ANNUAL_RESULT,
    AR_FINAL_MARK,
    AR_PERIOD,
    AR_RESULT_LABEL,
    AR_RESULT_PHRASE,
    AR_YEAR_HEADER,
    AR_YEAR_IN_ANNUAL_LINE,
    AR_YEAR_MARK,
    POR_EXTRACTION_PROMPT,
    _claude_extract_document,
    _clean_result,
    _guess_media_type,
    _parse_academic_record_text_fallback,
    _parse_por_text_fallback,
    _pdfplumber_extract_text,
    _read_file_as_base64,
    build_academic_record_passes,
    cache_document,
    extract_academic_record,
    extract_document_with_fallback,
    extract_proof_of_registration,
    get_cached_document,
    validate_extracted_modules,
)
from services.assistant.suggestions import (  # noqa: E402,F401
    MODULE_AND_PROGRAMME_INTENTS,
    MODULE_ONLY_INTENTS,
    NEXT_SUGGESTIONS,
    NO_WORDS,
    PERSONAL_INTENTS,
    SUGGESTION_OFFERS,
    SUGGESTION_QUESTIONS,
    YES_NO_FILLER,
    YES_WORDS,
    answered_key,
    classify_yes_no,
    get_module_label,
    get_programme_label,
    pick_suggestion,
    remember_answered,
)
from services.assistant.summaries import (  # noqa: E402,F401
    STATUS_WORDS,
    _attempts_text,
    summarize_academic_progress,
    summarize_admission_requirements,
    summarize_credits,
    summarize_electives,
    summarize_failure_impact,
    summarize_majors_compulsory,
    summarize_module,
    summarize_module_count,
    summarize_module_eligibility,
    summarize_modules,
    summarize_programme,
    summarize_programme_list,
    summarize_registration_check,
)
from services.assistant.answers import (  # noqa: E402,F401
    _route_answer,
    casual_reply,
    edition_needs_for_intent,
    format_structured_answer,
)
from services.assistant.context import (  # noqa: E402,F401
    _fallback_title,
    complete_context,
    generate_session_title,
    new_context,
)

MEMORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "conversation_memory.json")

def answer_question(question, known_codes, context=None):
    # The single entry point.
    context = context if context is not None else {}
    history = context.get("history", [])
    message = question.strip()

    prior_programme = context.get("last_programme_code")
    prior_module = context.get("last_module_code")

    def finish(answer, same_focus=True):
        limit = FOCUSED_HISTORY_LIMIT if same_focus else HISTORY_LIMIT
        history.append({"question": question, "answer": answer})
        context["history"] = history[-limit:]
        save_memory(context)
        return answer

    awaiting = context.get("awaiting_edition", False)
    pending_question = context.get("pending_question")
    suggestion = context.get("pending_suggestion")
    context["pending_suggestion"] = None   # an offer only lasts one turn
    notes = []
    detected = None
    ask_text = message

    # 1. reply to last turn's suggestion
    reply = classify_yes_no(message) if suggestion else None
    if reply == "no":
        return finish("No problem. What else would you like to know?")
    if reply == "yes":
        detected = {"intent": suggestion["intent"], "programme_code": suggestion["programme_code"],
                    "module_code": suggestion["module_code"], "programme_type": None}
        ask_text = suggestion["question"]

    # 1b. a programme outside what we cover -- say so plainly instead of guessing
    if detected is None:
        outside = unsupported_programme_code(message, known_codes)
        if outside:
            return finish(f"I don't have information on {outside} yet. For now I only cover "
                          f"{SUPPORTED_SCOPE}. Please check with your faculty office for other "
                          "programmes.")

    # 2. handbook edition commands / choices
    if detected is None:
        if is_ask_current_edition(message):
            current = get_edition(context.get("edition_id"))
            if current:
                return finish(f"I'm using {edition_display(current)}. "
                              "Tell me if you'd like to switch to a different handbook.")
            context["awaiting_edition"] = True
            return finish("No handbook has been chosen yet. " + build_edition_question())

        status, edition = find_edition_in_message(message, awaiting_edition=awaiting)
        if status == "unknown":
            context["awaiting_edition"] = True
            return finish(f"I don't have a {edition} handbook. " + build_edition_question())

        if status == "found":
            context["awaiting_edition"] = False
            if edition["id"] != context.get("edition_id"):
                switched = context.get("edition_id") is not None
                context["edition_id"] = edition["id"]
                notes.append(f"{'Switched to' if switched else 'Using'} {edition_display(edition)}.")

            if is_pure_edition_choice(message):
                if pending_question:
                    # the question the student asked before picking a handbook
                    context["pending_question"] = None
                    detected = pending_question["detected"]
                    ask_text = pending_question["question"]
                else:
                    note = " ".join(notes) or f"I'm already using {edition_display(edition)}."
                    return finish(note + " What would you like to know?")
            else:
                context["pending_question"] = None  # a new question replaces the held one

        elif is_switch_edition_request(message):
            context["awaiting_edition"] = True
            return finish(build_edition_question())

        elif awaiting:
            # asked "which handbook?" but got a different message -- treat it
            # as a new question (it will be asked again below if still needed)
            context["awaiting_edition"] = False
            context["pending_question"] = None

    # 3. the question itself
    if detected is None:
        detected = detect_intent(message, known_codes, context)
    intent = detected.get("intent")
    programme_code = detected.get("programme_code")
    module_code = detected.get("module_code")
    programme_type = detected.get("programme_type")
    print(f"[intent] {ask_text!r} -> intent={intent} programme={programme_code} "
          f"module={module_code} type={programme_type} edition={context.get('edition_id')}")

    edition_id = get_valid_edition_id(context)
    if edition_id is None and edition_needs_for_intent(intent, programme_code, module_code,
                                                      programme_type, context):
        context["awaiting_edition"] = True
        context["pending_question"] = {"question": ask_text, "detected": detected}
        if programme_code:
            context["last_programme_code"] = programme_code
        if module_code:
            context["last_module_code"] = module_code
        return finish(build_edition_question())

    # a turn counts as "still focused" if it resolved to the exact same programme/module already
    # being discussed
    same_focus = bool(
        (programme_code and programme_code == prior_programme)
        or (module_code and module_code == prior_module)
        or (not programme_code and not module_code and (prior_programme or prior_module))
    )

    if programme_code:
        context["last_programme_code"] = programme_code
    if module_code:
        context["last_module_code"] = module_code

    answer, meta = _route_answer(ask_text, intent, programme_code, module_code, programme_type,
                                 history, context, edition_id=edition_id)

    if notes:
        answer = " ".join(notes) + "\n\n" + answer

    if meta.get("programme_code"):
        # e.g. a registration check learns the programme from the uploaded
        # document follow-ups ("what are its electives?") should use it
        context["last_programme_code"] = meta["programme_code"]

    if meta.get("data_answer"):
        remember_answered(context, intent, meta.get("programme_code") or programme_code,
                          module_code, edition_id)
        next_step = pick_suggestion(intent,
                                    meta.get("programme_code") or programme_code
                                    or context.get("last_programme_code"),
                                    module_code, edition_id, context, extra=meta)
        if next_step:
            answer += "\n\n" + next_step["offer"]
            context["pending_suggestion"] = next_step

    return finish(answer, same_focus)

# Terminal test mode keeps its memory in conversation_memory.json.
PERSIST_TO_FILE = True

def load_memory():
    if os.path.exists(MEMORY_FILE):
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            return complete_context(json.load(f))
    return new_context()

def save_memory(context):
    if not PERSIST_TO_FILE:
        return
    with open(MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(context, f, indent=2)

if __name__ == "__main__":
    known_codes = get_programme_names()
    context = load_memory()

    print("UNIZULU Campus AI Assistant (terminal test mode)")
    print("Type 'exit' to quit.\n")
    if context["history"]:
        print(f"(resuming previous session -- {len(context['history'])} past exchange(s) loaded)")
        current = get_edition(context.get("edition_id"))
        if current:
            print(f"(handbook in use: {edition_display(current)})")
        print()

    while True:
        question = input("You: ").strip()
        if question.lower() in ("exit", "quit"):
            break
        if not question:
            continue

        answer = answer_question(question, known_codes, context)
        print(f"\nAssistant: {answer}\n")

    conn.close()
