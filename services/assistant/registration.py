"""Checking a student's registration against the handbook."""

import re

from .config import conn
from .editions import build_edition_question, get_valid_edition_id, require_edition
from .documents import build_academic_record_passes, get_cached_document


# Registration verification: checking a student's registration against what a specific
# curriculum year actually requires

def get_expected_modules_for_year(programme_code, year, *, edition_id):
    # Everything expected at a given curriculum year for a programme.
    cur = conn.cursor()
    cur.execute("""
        SELECT m.module_code, m.module_name, m.credit_value,
               pm.effective_type, pm.elective_group, pm.choose_count
        FROM programme_modules pm
        JOIN modules m ON pm.module_id = m.module_id
        WHERE pm.programme_code = %s AND COALESCE(pm.expected_year, m.year) = %s
          AND pm.handbook_edition_id = %s
    """, (programme_code, year, require_edition(edition_id)))
    rows = cur.fetchall()
    cur.close()
    return rows

def get_effective_years_for_modules(programme_code, module_codes, *, edition_id):
    # Looks up each given module's real curriculum year within this one programme, independent
    # of the order the codes appear in on a registration document.
    if not module_codes:
        return {}
    cur = conn.cursor()
    cur.execute("""
        SELECT m.module_code, COALESCE(pm.expected_year, m.year) AS effective_year
        FROM programme_modules pm
        JOIN modules m ON pm.module_id = m.module_id
        WHERE pm.programme_code = %s AND m.module_code = ANY(%s)
          AND pm.handbook_edition_id = %s
    """, (programme_code, module_codes, require_edition(edition_id)))
    rows = cur.fetchall()
    cur.close()
    return {code: year for code, year in rows}

def group_registered_modules_by_year(programme_code, registered_module_codes, *, edition_id):
    # Groups a registration's module codes by which curriculum year they actually belong to.
    years = get_effective_years_for_modules(programme_code, registered_module_codes, edition_id=edition_id)
    grouped = {}
    unrecognised = []
    for code in registered_module_codes:
        year = years.get(code)
        if year is None:
            unrecognised.append(code)
        else:
            grouped.setdefault(year, []).append(code)
    return grouped, unrecognised

def check_year_completeness(programme_code, year, registered_codes_for_year, *, edition_id):
    # Compares what's registered for one curriculum year against what that year actually
    # requires: every compulsory/major module
    expected_rows = get_expected_modules_for_year(programme_code, year, edition_id=edition_id)
    registered = set(registered_codes_for_year)

    missing_compulsory = []
    elective_groups = {}

    for module_code, module_name, credit_value, effective_type, elective_group, choose_count in expected_rows:
        if elective_group:
            g = elective_groups.setdefault(elective_group, {
                "choose_count": choose_count or 1, "options": [], "chosen": []
            })
            g["options"].append((module_code, module_name))
            if module_code in registered:
                g["chosen"].append((module_code, module_name))
        elif effective_type in ("Major", "Compulsory") and module_code not in registered:
            missing_compulsory.append((module_code, module_name))

    unsatisfied_electives = [
        {"group": group_name, "expected_count": info["choose_count"],
         "found_count": len(info["chosen"]), "options": info["options"],
         "chosen": info["chosen"]}
        for group_name, info in elective_groups.items()
        if len(info["chosen"]) < info["choose_count"]
    ]

    return {"year": year, "missing_compulsory": missing_compulsory,
            "unsatisfied_electives": unsatisfied_electives}

def resolve_missing_against_academic_record(missing_modules, academic_record_passes):
    # Splits modules that appear missing from a registration into two groups
    resolved, still_missing = [], []
    for module_code, module_name in missing_modules:
        if academic_record_passes and module_code in academic_record_passes:
            resolved.append((module_code, module_name))
        else:
            still_missing.append((module_code, module_name))
    return resolved, still_missing

def check_full_registration(programme_code, registered_module_codes, academic_record_passes=None, *, edition_id):
    # The complete registration check: groups a registration by the real curriculum year each
    # module belongs to
    grouped, unrecognised = group_registered_modules_by_year(programme_code, registered_module_codes, edition_id=edition_id)

    year_results = []
    for year, codes in sorted(grouped.items()):
        check = check_year_completeness(programme_code, year, codes, edition_id=edition_id)
        resolved, still_missing = resolve_missing_against_academic_record(
            check["missing_compulsory"], academic_record_passes
        )
        check["resolved_compulsory"] = resolved
        check["missing_compulsory"] = still_missing

        # electives get the same treatment as compulsory modules
        resolved_groups, still_unsatisfied = [], []
        for g in check["unsatisfied_electives"]:
            chosen_codes = {c for c, n in g["chosen"]}
            passed_earlier = [(c, n) for c, n in g["options"]
                              if academic_record_passes and c in academic_record_passes
                              and c not in chosen_codes]
            g["passed_earlier"] = passed_earlier
            if g["found_count"] + len(passed_earlier) >= g["expected_count"]:
                resolved_groups.append(g)
            else:
                still_unsatisfied.append(g)
        check["resolved_electives"] = resolved_groups
        check["unsatisfied_electives"] = still_unsatisfied
        year_results.append(check)

    return {
        "programme_code": programme_code,
        "edition_id": edition_id,
        "years_covered": sorted(grouped.keys()),
        "year_results": year_results,
        "unrecognised_modules": unrecognised,
        "academic_record_used": academic_record_passes is not None,
    }

def check_registration_from_context(context, fallback_programme_code=None):
    # Ties a cached, already-extracted proof of registration (and academic record, if one was
    # also uploaded) to check_full_registration().
    por = get_cached_document(context, "proof_of_registration")
    if not por or not por.get("modules"):
        return {"status": "needs_por"}

    edition_id = get_valid_edition_id(context)
    if edition_id is None:
        return {"status": "needs_edition", "message": build_edition_question()}

    programme_code = por.get("programme_code") or fallback_programme_code
    if not programme_code:
        return {"status": "needs_programme"}

    # normalise before matching: "4cps231", " 4CPS231 " and "4CPS 231"
    # must all match 4CPS231; duplicates (e.g. from multi-page uploads) removed
    registered_codes = []
    for m in por["modules"]:
        if m.get("is_cancelled"):
            continue
        code = re.sub(r"\s+", "", str(m.get("module_code") or "")).upper()
        if code and code not in registered_codes:
            registered_codes.append(code)

    academic_record = get_cached_document(context, "academic_record")
    academic_record_passes = build_academic_record_passes(academic_record) if academic_record else None

    result = check_full_registration(programme_code, registered_codes, academic_record_passes,
                                     edition_id=edition_id)
    result["academic_record_low_confidence"] = bool(
        academic_record and academic_record.get("extraction_status") == "low_confidence")
    return {"status": "ok", "result": result}
