"""Writing the answer: routing an intent to its lookup, Claude formatting, small talk."""

from .config import CLAUDE_MODEL, client, extract_text
from .editions import build_edition_question, edition_display, get_edition
from .intents import SUPPORTED_SCOPE
from .handbook_queries import get_admission_requirements, get_credits_total, get_electives_for_programme, get_majors_compulsory_for_programme, get_minimum_credits_for_admission, get_module_by_code, get_module_count_data, get_modules_for_programme, get_programme_by_code, get_programmes_by_type
from .registration import check_registration_from_context
from .student_record import check_academic_progress, check_module_eligibility, check_module_failure_impact, get_academic_history, resolve_personal_programme
from .documents import get_cached_document
from .summaries import summarize_academic_progress, summarize_admission_requirements, summarize_credits, summarize_electives, summarize_failure_impact, summarize_majors_compulsory, summarize_module, summarize_module_count, summarize_module_eligibility, summarize_modules, summarize_programme, summarize_programme_list, summarize_registration_check


def edition_needs_for_intent(intent, programme_code, module_code, programme_type, context):
    # True only when this intent will actually query handbook data with the codes it has -- so
    # the student is never asked "which handbook?" for a greeting
    if intent in ("programme_lookup", "list_modules", "list_electives", "majors_compulsory",
                  "credits_total", "module_count", "admission_requirements"):
        return bool(programme_code)
    if intent in ("module_lookup", "prerequisites"):
        return bool(module_code)
    if intent == "list_by_type":
        return bool(programme_type)
    if intent == "failure_impact":
        return bool(programme_code and module_code)
    if intent == "registration_check":
        # no upload yet means the answer is "please upload" -- no edition needed
        por = get_cached_document(context, "proof_of_registration")
        return bool(por and por.get("modules"))
    if intent == "module_eligibility":
        return bool(module_code)
    if intent == "academic_progress":
        # no record or no programme means a plain "please upload / which
        # programme?" reply -- no edition needed for that
        return bool(get_academic_history(context) and resolve_personal_programme(programme_code, context))
    return False

def format_structured_answer(question, data_summary, edition=None):
    handbook_note = ""
    if edition:
        handbook_note = (
            f"\nAll of this data comes from {edition_display(edition)}. Start the "
            f"answer by saying, in a few words, that it is based on the "
            f"{edition['year']} handbook.\n"
        )

    prompt = f"""Answer the student's question using ONLY the data below.
Do not add, infer, or guess anything not present in this data.
{handbook_note}
Answer directly and specifically what was asked -- don't just recite
every line of the data if only part of it is relevant to the question.

If the data contains a VERDICT line, give that verdict clearly and first --
it was worked out from the student's own academic record and the handbook.
Speak to the student directly ("you have passed...", "you still need...").

Do NOT end with a question, an offer of further help, or suggestions of
what to ask next -- one follow-up suggestion is added separately after
your answer.

Question: "{question}"

DATA:
{data_summary}"""

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    return extract_text(response)

def casual_reply(question, history=None):
    messages = []
    for turn in (history or []):
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({"role": "assistant", "content": turn["answer"]})
    messages.append({"role": "user", "content": question})

    system_prompt = (
        "You are UNIZULU's campus assistant chatbot. Reply briefly and "
        "warmly to this greeting/small talk. If this looks like the start "
        "of a conversation, briefly mention you can help with programme "
        "modules, electives, credits to graduate, admission requirements, "
        "or module prerequisites -- in one short sentence, not a list."
    )

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=300,
        system=system_prompt,
        messages=messages,
    )
    return extract_text(response)

def _route_answer(question, intent, programme_code, module_code, programme_type, history, context,
                  edition_id=None):
    # The actual routing chain - pulled out of answer_question() so memory bookkeeping can be
    # centralized there regardless of which branch below fires.
    meta = {"data_answer": False}
    if intent == "casual":
        return casual_reply(question, history), meta

    edition = get_edition(edition_id)
    if edition_needs_for_intent(intent, programme_code, module_code, programme_type, context) and not edition:
        # answer_question() asks before routing, so this is only a safety net
        return build_edition_question(), meta

    def data(summary):
        meta["data_answer"] = True
        return format_structured_answer(question, summary, edition), meta

    if intent == "programme_lookup" and programme_code:
        row = get_programme_by_code(programme_code, edition_id=edition_id)
        return data(summarize_programme(row))

    if intent == "list_by_type" and programme_type:
        rows = get_programmes_by_type(programme_type, edition_id=edition_id)
        return data(summarize_programme_list(programme_type, rows))

    if intent == "module_lookup" and module_code:
        row = get_module_by_code(module_code, edition_id=edition_id)
        return data(summarize_module(row))

    if intent == "list_modules" and programme_code:
        rows = get_modules_for_programme(programme_code, edition_id=edition_id)
        return data(summarize_modules(programme_code, rows))

    if intent == "list_electives" and programme_code:
        rows = get_electives_for_programme(programme_code, edition_id=edition_id)
        return data(summarize_electives(programme_code, rows))

    if intent == "majors_compulsory" and programme_code:
        rows = get_majors_compulsory_for_programme(programme_code, edition_id=edition_id)
        return data(summarize_majors_compulsory(programme_code, rows))

    if intent == "prerequisites" and module_code:
        row = get_module_by_code(module_code, edition_id=edition_id)
        return data(summarize_module(row))

    if intent == "credits_total" and programme_code:
        rows = get_credits_total(programme_code, edition_id=edition_id)
        return data(summarize_credits(programme_code, rows))

    if intent == "module_count" and programme_code:
        rows = get_module_count_data(programme_code, edition_id=edition_id)
        return data(summarize_module_count(programme_code, rows))

    if intent == "admission_requirements" and programme_code:
        rows = get_admission_requirements(programme_code, edition_id=edition_id)
        minimum_credits = get_minimum_credits_for_admission(programme_code, edition_id=edition_id)
        summary = summarize_admission_requirements(programme_code, rows, minimum_credits)
        return data(summary)

    if intent == "failure_impact" and programme_code and module_code:
        impact = check_module_failure_impact(programme_code, module_code, edition_id=edition_id)
        summary = summarize_failure_impact(programme_code, module_code, impact)
        return data(summary)

    if intent == "module_eligibility" and module_code:
        prog = resolve_personal_programme(programme_code, context)
        r = check_module_eligibility(prog, module_code, context, edition_id=edition_id)
        if prog:
            meta["programme_code"] = prog
        summary = summarize_module_eligibility(r)
        record = get_cached_document(context, "academic_record")
        if record and record.get("extraction_status") == "low_confidence":
            summary += ("\nNote: the academic record was read with the backup text reader, "
                        "so some results may be missing or misread.")
        return data(summary)

    if intent == "academic_progress":
        if not get_academic_history(context):
            return ("I don't have your academic record yet. Please upload it (as a PDF "
                    "from iEnabler) and I can tell you what you've passed, what's outstanding, "
                    "and how many credits you have."), meta
        prog = resolve_personal_programme(programme_code, context)
        if not prog:
            return ("Which programme are you registered for? Tell me its name or code "
                    "(for example 4BSC21) and I'll check your record against it."), meta
        meta["programme_code"] = prog
        summary = summarize_academic_progress(check_academic_progress(prog, context, edition_id=edition_id))
        record = get_cached_document(context, "academic_record")
        if record and record.get("extraction_status") == "low_confidence":
            summary += ("\nNote: the academic record was read with the backup text reader, "
                        "so some results may be missing or misread.")
        return data(summary)

    if intent == "registration_check":
        outcome = check_registration_from_context(context, fallback_programme_code=programme_code)

        if outcome["status"] == "needs_por":
            return (
                "I don't have a proof of registration to check yet. Please "
                "upload it (as a PDF from iEnabler) and I can check it against "
                "your programme's curriculum."
            ), meta
        if outcome["status"] == "needs_edition":
            return outcome["message"], meta
        if outcome["status"] == "needs_programme":
            return (
                "I have your proof of registration, but couldn't tell which "
                "programme it's for. Could you confirm your programme name "
                "or code?"
            ), meta

        result = outcome["result"]
        for yr in result["year_results"]:
            if yr["missing_compulsory"]:
                meta["first_missing_module"] = yr["missing_compulsory"][0][0]
                break
        meta["programme_code"] = result["programme_code"]
        summary = summarize_registration_check(result)
        return data(summary)

    return (
        f"I couldn't find information to answer that. I currently cover {SUPPORTED_SCOPE}. "
        "I can help with: "
        "a programme's modules, electives, or majors/compulsory modules; "
        "total credits or number of modules to graduate; admission "
        "requirements; prerequisites for a specific module; or a "
        "programme's name, faculty, and duration. Try asking about one of "
        "those, or name a specific programme or module code."
    ), meta
