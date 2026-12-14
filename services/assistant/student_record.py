"""A student's own academic history: eligibility, progress, failure impact."""

import re

from .config import conn
from .editions import require_edition
from .handbook_queries import get_elective_group_options, get_module_by_code, get_module_info_in_programme, get_programme_curriculum
from .documents import get_cached_document


# Personal answers from the student's own academic record.

def _norm_code(code):
    return re.sub(r"\s+", "", str(code or "")).upper()

def get_academic_history(context):
    # The cached academic record as
    record = get_cached_document(context, "academic_record")
    if not record or not record.get("years"):
        return None
    history = {}
    for year in record["years"]:
        for m in year.get("modules", []):
            code = _norm_code(m.get("module_code"))
            if not code:
                continue
            history.setdefault(code, []).append({
                "academic_year": year.get("academic_year"),
                "period": m.get("academic_period"),
                "year_mark": m.get("year_mark"),
                "final_mark": m.get("final_mark"),
                "result": (m.get("result") or "").strip().upper() or None,
            })
    for attempts in history.values():
        attempts.sort(key=lambda a: (a["academic_year"] or 0))
    return history

def module_status(history, module_code):
    # 'passed' | 'failed' (attempted, never passed) | 'cancelled' (only ever cancelled) |
    # 'no_result' (attempt with no result yet) | 'not_taken'.
    attempts = (history or {}).get(module_code, [])
    if not attempts:
        return "not_taken"
    results = [a["result"] or "" for a in attempts]
    if any(r.startswith("PASS") for r in results):
        return "passed"
    if any(r.startswith(("FAIL", "ABSENT", "NOT ADMITTED")) for r in results):
        return "failed"
    if results and all("CANCEL" in r for r in results):
        return "cancelled"
    return "no_result"

def get_registered_now(context):
    # Module codes on the current proof of registration (not cancelled).
    por = get_cached_document(context, "proof_of_registration")
    if not por:
        return set()
    return {_norm_code(m.get("module_code")) for m in por.get("modules", []) if not m.get("is_cancelled")}

def resolve_personal_programme(programme_code, context):
    # The programme for a personal question: named in the question, else from the proof of
    # registration, else the last one discussed.
    por = get_cached_document(context, "proof_of_registration") or {}
    return programme_code or por.get("programme_code") or context.get("last_programme_code")

def check_module_eligibility(programme_code, module_code, context, *, edition_id):
    # Everything needed to answer "should I / can I do <module>?" for THIS student: their own
    # attempts at it, each prerequisite's status in their record
    history = get_academic_history(context)
    registered_now = get_registered_now(context)
    module = get_module_by_code(module_code, edition_id=edition_id)
    if not module:
        return {"found": False, "module_code": module_code}
    code, name, credit, nqf, year, sem, prereqs, coreqs = module

    result = {
        "found": True, "module_code": code, "module_name": name, "credits": credit,
        "year": year, "semester": sem, "programme_code": programme_code,
        "record_available": history is not None,
        "own_status": module_status(history, code),
        "own_attempts": (history or {}).get(code, []),
        "registered_now": code in registered_now,
        "prerequisites": [(p, module_status(history, p)) for p in (prereqs or [])],
        "corequisites": [(c, module_status(history, c), c in registered_now) for c in (coreqs or [])],
        "in_programme": None, "effective_type": None, "group": None,
    }

    if programme_code:
        cur = conn.cursor()
        cur.execute("""
            SELECT pm.effective_type, pm.elective_group, pm.choose_count,
                   COALESCE(pm.expected_year, m.year)
            FROM programme_modules pm JOIN modules m ON pm.module_id = m.module_id
            WHERE pm.programme_code = %s AND m.module_code = %s AND pm.handbook_edition_id = %s
        """, (programme_code, code, require_edition(edition_id)))
        placements = cur.fetchall()
        cur.close()
        result["in_programme"] = bool(placements)
        if placements:
            # a module can be listed twice (e.g. compulsory AND in a group) --
            # compulsory/major wins, since it then has to be done regardless
            placements.sort(key=lambda r: 0 if r[0] in ("Major", "Compulsory") else 1)
            etype, group, choose, eff_year = placements[0]
            result["effective_type"] = etype
            result["curriculum_year"] = eff_year
            if group and etype not in ("Major", "Compulsory"):
                options = get_elective_group_options(programme_code, group, eff_year, edition_id=edition_id)
                compulsory_codes = {r[0] for r in get_programme_curriculum(programme_code, edition_id=edition_id)
                                    if r[6] in ("Major", "Compulsory")}
                # a module the handbook lists as compulsory AND as a group option is needed
                # anyway, so it can't be what covers the elective group
                others = [(c, n) for c, n, _ in options if c != code and c not in compulsory_codes]
                result["group"] = {
                    "name": group, "choose_count": choose or 1,
                    "other_options": others,
                    "others_passed": [(c, n) for c, n in others if module_status(history, c) == "passed"],
                    "others_registered_now": [(c, n) for c, n in others if c in registered_now],
                }
    return result

def check_academic_progress(programme_code, context, *, edition_id):
    # The student's record laid against their programme's curriculum: per curriculum year, which
    # compulsory modules and elective groups are done
    history = get_academic_history(context) or {}
    registered_now = get_registered_now(context)
    rows = get_programme_curriculum(programme_code, edition_id=edition_id)
    in_programme = {r[0] for r in rows}
    compulsory_codes = {r[0] for r in rows if r[6] in ("Major", "Compulsory")}

    years = {}
    groups = {}
    total_required = 0
    credits_passed = 0
    seen_group_keys = set()
    for code, name, credit, year, sem, eff_year, etype, group, choose in rows:
        y = years.setdefault(eff_year, {"year": eff_year, "passed": [], "registered_now": [],
                                        "failed": [], "not_taken": [], "groups": []})
        if group and etype not in ("Major", "Compulsory"):
            key = (eff_year, group)
            g = groups.get(key)
            if not g:
                g = {"name": group, "choose_count": choose or 1, "options": [], "passed": [],
                     "registered_now": [], "failed": [], "credit": credit}
                groups[key] = g
                y["groups"].append(g)
            g["options"].append((code, name))
            if code in compulsory_codes:
                # listed as compulsory too -- counted there, not towards the group
                continue
            st = module_status(history, code)
            if st == "passed":
                g["passed"].append((code, name))
            elif code in registered_now:
                g["registered_now"].append((code, name))
            elif st == "failed":
                g["failed"].append((code, name))
            # credits: same de-duplication as summarize_credits()
            if (year, sem, group) not in seen_group_keys:
                seen_group_keys.add((year, sem, group))
                total_required += credit * (choose or 1)
            continue

        total_required += credit
        st = module_status(history, code)
        if st == "passed":
            y["passed"].append((code, name))
            credits_passed += credit
        elif code in registered_now:
            y["registered_now"].append((code, name))
        elif st == "failed":
            y["failed"].append((code, name))
        else:
            y["not_taken"].append((code, name))

    for g in groups.values():
        credits_passed += g["credit"] * min(len(g["passed"]), g["choose_count"])

    failed_not_passed = sorted(c for c in history if module_status(history, c) == "failed")
    passed_outside = sorted(c for c in history
                            if module_status(history, c) == "passed" and c not in in_programme)
    return {
        "programme_code": programme_code, "record_available": bool(history),
        "years": [years[k] for k in sorted(years)],
        "credits_passed": credits_passed, "credits_required": total_required,
        "failed_not_yet_passed": failed_not_passed,
        "passed_outside_programme": passed_outside,
        "record_years": sorted({a["academic_year"] for att in history.values() for a in att
                                if a["academic_year"]}),
    }

def get_modules_blocked_by(programme_code, module_code, *, edition_id):
    # Every module in this programme that lists module_code as a prerequisite.
    cur = conn.cursor()
    cur.execute("""
        SELECT m.module_code, m.module_name, pm.effective_type, pm.elective_group, pm.choose_count
        FROM programme_modules pm
        JOIN modules m ON pm.module_id = m.module_id
        WHERE pm.programme_code = %s AND %s = ANY(m.prerequisite_subjects)
          AND pm.handbook_edition_id = %s
    """, (programme_code, module_code, require_edition(edition_id)))
    rows = cur.fetchall()
    cur.close()
    return rows

def count_elective_group_alternatives(programme_code, elective_group, exclude_module_code, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*)
        FROM programme_modules pm
        JOIN modules m ON pm.module_id = m.module_id
        WHERE pm.programme_code = %s AND pm.elective_group = %s AND m.module_code != %s
          AND pm.handbook_edition_id = %s
    """, (programme_code, elective_group, exclude_module_code, require_edition(edition_id)))
    count = cur.fetchone()[0]
    cur.close()
    return count

def check_module_failure_impact(programme_code, module_code, *, edition_id):
    # Single-hypothetical-failure impact check: assumes everything else in the programme is
    # passed
    info = get_module_info_in_programme(programme_code, module_code, edition_id=edition_id)
    if not info:
        return {"found": False}

    year, credit_value, effective_type, elective_group, choose_count = info

    result = {
        "found": True,
        "module_code": module_code,
        "year": year,
        "effective_type": effective_type,
        "blocked_modules": [],
        "at_risk_electives": [],
        "safe_electives": [],
    }

    # Downstream blocking check - one hop only
    dependents = get_modules_blocked_by(programme_code, module_code, edition_id=edition_id)
    for dep_code, dep_name, dep_effective_type, dep_group, dep_choose in dependents:
        if dep_effective_type in ("Major", "Compulsory") or not dep_group:
            result["blocked_modules"].append((dep_code, dep_name))
        else:
            alternatives = count_elective_group_alternatives(programme_code, dep_group, dep_code,
                                                             edition_id=edition_id)
            if alternatives >= (dep_choose or 1):
                result["safe_electives"].append((dep_code, dep_name, dep_group))
            else:
                result["at_risk_electives"].append((dep_code, dep_name, dep_group))

    return result
