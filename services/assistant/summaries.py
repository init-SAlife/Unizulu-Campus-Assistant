"""Turning SQL rows into short fact summaries for the answer writer."""


def summarize_modules(programme_code, rows):
    if not rows:
        return f"No modules found for {programme_code}."
    lines = [f"Modules for {programme_code}:"]
    for code, name, credit, year, sem, etype, group, choose in rows:
        line = f"{code} - {name} ({credit} credits, Year {year} Sem {sem}, {etype}"
        if group:
            line += f", group {group}, choose {choose}"
        line += ")"
        lines.append(line)
    return "\n".join(lines)

def summarize_electives(programme_code, rows):
    if not rows:
        return f"{programme_code} has no elective modules -- every module in this programme is compulsory or a major."
    lines = [f"Electives for {programme_code}:"]
    for code, name, year, sem, group, choose in rows:
        lines.append(f"{code} - {name} (Year {year} Sem {sem}, group {group}, choose {choose})")
    return "\n".join(lines)

def summarize_majors_compulsory(programme_code, rows):
    if not rows:
        return f"No major/compulsory modules found for {programme_code}."
    lines = [f"Majors/Compulsory modules for {programme_code}:"]
    for code, name, year, sem, etype in rows:
        lines.append(f"{code} - {name} (Year {year} Sem {sem}, {etype})")
    return "\n".join(lines)

def summarize_module(row):
    if not row:
        return "No module found with that code."
    code, name, credit, nqf, year, sem, prereq, coreq = row
    lines = [
        f"{code} - {name}",
        f"Credits: {credit}, NQF level: {nqf}, Year {year} Semester {sem}",
        f"Prerequisites: {', '.join(prereq) if prereq else 'None'}",
        f"Co-requisites: {', '.join(coreq) if coreq else 'None'}",
    ]
    if prereq:
        lines.append(
            f"Registration rule: a student must have PASSED every listed "
            f"prerequisite ({', '.join(prereq)}) before registering for {code}. "
            f"A student who failed a prerequisite cannot register for {code} "
            f"until they pass it."
        )
    else:
        lines.append(f"Registration rule: {code} has no prerequisites, so it can be registered for directly.")
    return "\n".join(lines)

def summarize_credits(programme_code, rows):
    if not rows:
        return f"No credit data found for {programme_code}."
    seen_groups = {}
    total = 0
    for year, sem, credit, group, choose in rows:
        if group:
            key = (year, sem, group)
            if key not in seen_groups:
                seen_groups[key] = True
                total += credit * (choose or 1)
        else:
            total += credit
    return f"{programme_code} total credits to graduate: {total}"

def summarize_module_count(programme_code, rows):
    if not rows:
        return f"No module data found for {programme_code}."
    seen_groups = {}
    count = 0
    for year, sem, group, choose in rows:
        if group:
            key = (year, sem, group)
            if key not in seen_groups:
                seen_groups[key] = True
                count += choose or 1
        else:
            count += 1
    return f"A student completing {programme_code} takes {count} modules in total to graduate."

def summarize_programme(row):
    if not row:
        return "No programme found with that code."
    (code, name, ptype, faculty, departments, degree_designator,
     duration_years, total_credits, intake, readmission_policy) = row
    lines = [
        f"{code} - {name} ({ptype})",
        f"Degree: {degree_designator}",
        f"Faculty: {faculty}",
        f"Department(s): {departments}",
        f"Duration: {duration_years} years, Total credits to graduate: {total_credits}",
        f"Intake: {intake}",
        f"Readmission policy: {readmission_policy}",
    ]
    return "\n".join(lines)

def summarize_admission_requirements(programme_code, rows, minimum_credits=None):
    if not rows and not minimum_credits:
        return f"No admission requirements found for {programme_code}."

    lines = [f"Admission requirements for {programme_code}:"]

    if minimum_credits:
        lines.append(f"- Minimum credits for admission: {minimum_credits}")

    for subject, pct, level in rows:
        if pct is not None and level is not None:
            lines.append(f"- A pass of at least {pct}% (Level {level}) in {subject}")
        else:
            # conditional/non-standard requirements that don't reduce to a
            # single percentage/level are stored as descriptive text instead
            lines.append(f"- {subject}")
    return "\n".join(lines)

def summarize_failure_impact(programme_code, module_code, result):
    if not result["found"]:
        return f"{module_code} is not part of {programme_code}'s curriculum, so no data is available."

    lines = [f"Impact of failing {module_code} in {programme_code} (Year {result['year']}, {result['effective_type']}):"]

    lines.append(
        "- This check covers which modules list this one as a prerequisite. The data "
        "does not include year-progression credit rules, so it cannot say whether "
        "failing this module blocks moving to the next year as a whole or adds a year "
        "to the degree -- only its direct effect on the modules below."
    )

    if result["blocked_modules"]:
        lines.append(f"- These modules require {module_code} as a prerequisite and would be directly blocked until it's passed:")
        for code, name in result["blocked_modules"]:
            lines.append(f"  - {code} ({name})")
    if result["at_risk_electives"]:
        lines.append(f"- These elective options require {module_code}, and failing it leaves too few alternatives to satisfy their elective group's requirement:")
        for code, name, group in result["at_risk_electives"]:
            lines.append(f"  - {code} ({name}), elective group {group}")
    if result["safe_electives"]:
        lines.append(f"- These elective options require {module_code}, but enough alternatives remain in their elective group, so that requirement is still satisfiable without them:")
        for code, name, group in result["safe_electives"]:
            lines.append(f"  - {code} ({name}), elective group {group}")
    if not result["blocked_modules"] and not result["at_risk_electives"] and not result["safe_electives"]:
        lines.append(f"- No other modules in {programme_code} list {module_code} as a prerequisite.")

    return "\n".join(lines)

def summarize_registration_check(result):
    years_str = ", ".join(str(y) for y in result["years_covered"]) or "none recognised"
    lines = [f"Registration check for {result['programme_code']} -- years covered: {years_str}"]

    if result["unrecognised_modules"]:
        lines.append(
            "Modules not recognised as part of this programme at all: "
            + ", ".join(result["unrecognised_modules"])
        )

    has_unresolved = any(yr["missing_compulsory"] or yr["unsatisfied_electives"]
                         for yr in result["year_results"])

    if result.get("academic_record_low_confidence"):
        lines.append(
            "Note: the academic record was read with the backup text reader, not "
            "the main one, so some modules or results may have been missed or "
            "misread. Treat 'confirmed passed' below with some caution."
        )

    if not result["academic_record_used"] and has_unresolved:
        lines.append(
            "Some modules expected in an earlier year are absent from this "
            "registration, and without an academic record there's no way to "
            "confirm whether they've already been passed or are a genuine "
            "gap. Please upload your academic record so this can be checked properly."
        )

    for yr in result["year_results"]:
        lines.append(f"\nYear {yr['year']}:")

        if yr["resolved_compulsory"]:
            codes = ", ".join(f"{c} ({n})" for c, n in yr["resolved_compulsory"])
            lines.append(f"  Confirmed already passed (correctly absent this year): {codes}")

        if yr["missing_compulsory"]:
            codes = ", ".join(f"{c} ({n})" for c, n in yr["missing_compulsory"])
            if result["academic_record_used"]:
                lines.append(f"  MISSING -- expected but not registered, and not found as passed in the academic record: {codes}")
            else:
                lines.append(f"  UNRESOLVED -- expected but not registered this year, and not yet checked against an academic record: {codes}")
        elif not yr["resolved_compulsory"]:
            lines.append("  All compulsory/major modules for this year are accounted for.")

        for g in yr.get("resolved_electives", []):
            parts = [f"{c} ({n})" for c, n in g["chosen"]]
            parts += [f"{c} ({n}), passed in an earlier year" for c, n in g["passed_earlier"]]
            lines.append(f"  Elective group {g['group']}: satisfied by " + "; ".join(parts))

        if yr["unsatisfied_electives"]:
            for g in yr["unsatisfied_electives"]:
                opts = ", ".join(c for c, n in g["options"])
                found = ", ".join(c for c, n in g["chosen"] + g.get("passed_earlier", [])) or "none"
                status = "" if result["academic_record_used"] else \
                    " (not yet checked against an academic record -- it may have been passed in an earlier year)"
                lines.append(
                    f"  Elective group {g['group']}: needs {g['expected_count']} chosen, "
                    f"only {g['found_count'] + len(g.get('passed_earlier', []))} found ({found}) "
                    f"-- options are {opts}{status}"
                )
        elif not yr.get("resolved_electives"):
            lines.append("  All elective group requirements for this year are satisfied.")

    return "\n".join(lines)

STATUS_WORDS = {"passed": "PASSED", "failed": "attempted but NOT passed", "cancelled": "cancelled (never completed)",
                "no_result": "attempted, no result recorded yet", "not_taken": "not taken yet"}

def _attempts_text(attempts):
    parts = []
    for a in attempts:
        bits = [str(a["academic_year"] or "?")]
        if a["period"]:
            bits.append(a["period"])
        if a["final_mark"] is not None:
            bits.append(f"final mark {a['final_mark']}")
        bits.append(a["result"] or "no result")
        parts.append(" / ".join(bits))
    return "; ".join(parts)

def summarize_module_eligibility(r):
    if not r["found"]:
        return f"No module {r['module_code']} was found in this handbook edition."
    code = r["module_code"]
    lines = [f"Personal check for {code} - {r['module_name']} ({r['credits']} credits, "
             f"Year {r['year']} Semester {r['semester']})"]

    if not r["record_available"]:
        lines.append("No academic record has been uploaded, so the student's own results are NOT known. "
                     "Only the handbook rules below can be given; ask the student to upload their "
                     "academic record for a personal answer.")

    if r["own_attempts"]:
        lines.append(f"The student's own attempts at {code}: {_attempts_text(r['own_attempts'])}")
    elif r["record_available"]:
        lines.append(f"The academic record shows no attempt at {code}.")
    if r["registered_now"]:
        lines.append(f"{code} IS on the student's current proof of registration.")

    if r["programme_code"]:
        if r["in_programme"] is False:
            lines.append(f"{code} is NOT part of programme {r['programme_code']} in this handbook.")
        elif r["in_programme"]:
            if r["group"]:
                g = r["group"]
                others = ", ".join(f"{c} ({n})" for c, n in g["other_options"]) or "none"
                lines.append(f"In {r['programme_code']}, {code} is an ELECTIVE in group {g['name']}: "
                             f"choose {g['choose_count']} from {code} and {others}.")
            else:
                lines.append(f"In {r['programme_code']}, {code} is {r['effective_type'].upper()} "
                             f"(required for the programme).")
    else:
        lines.append("The student's programme is not known, so its place in their programme can't be checked.")

    if r["prerequisites"]:
        lines.append("Prerequisites (must be PASSED before registering): " + "; ".join(
            f"{p}: {STATUS_WORDS[st] if r['record_available'] else 'unknown (no record)'}"
            for p, st in r["prerequisites"]))
    else:
        lines.append(f"{code} has no prerequisites.")
    if r["corequisites"]:
        lines.append("Co-requisites (passed before, or taken in the same period): " + "; ".join(
            f"{c}: {STATUS_WORDS[st] if r['record_available'] else 'unknown (no record)'}"
            + (", registered now" if now else "") for c, st, now in r["corequisites"]))

    # verdict computed here, never left to Claude
    missing = [p for p, st in r["prerequisites"] if st != "passed"]
    verdict = []
    if r["own_status"] == "passed":
        verdict.append(f"The student has ALREADY PASSED {code}; they do not need to take it again.")
    elif r["programme_code"] and r["in_programme"] is False:
        verdict.append(f"{code} is not part of the student's programme, so they do not need it for their degree.")
    else:
        g = r["group"]
        covered_by = (g["others_passed"] + g["others_registered_now"]) if g else []
        if g and len(covered_by) >= g["choose_count"]:
            names = ", ".join(f"{c} ({n})" for c, n in covered_by)
            verdict.append(f"The student does NOT need {code}: elective group {g['name']} "
                           f"(choose {g['choose_count']}) is already covered by {names} "
                           f"(passed or registered now).")
        elif r["record_available"] and missing:
            verdict.append(f"The student is NOT yet eligible to register for {code}: prerequisite(s) not "
                           f"passed: {', '.join(missing)}.")
        elif r["record_available"]:
            need = "needs" if (r["in_programme"] and not g) else "may take"
            verdict.append(f"All prerequisites are passed, so the student is ELIGIBLE to register for "
                           f"{code}" + (f" and {need} it for their programme." if r["in_programme"] else "."))
        if r["own_status"] == "failed":
            verdict.append(f"They attempted {code} before without passing it.")
    if verdict:
        lines.append("VERDICT: " + " ".join(verdict))
    return "\n".join(lines)

def summarize_academic_progress(r):
    if not r["record_available"]:
        return "No academic record has been uploaded, so the student's results are not known."
    fmt = lambda items: ", ".join(f"{c} ({n})" for c, n in items)
    lines = [f"Academic progress for {r['programme_code']} (record covers "
             f"{', '.join(str(y) for y in r['record_years']) or 'unknown years'}):",
             f"Credits passed towards the programme: {r['credits_passed']} of {r['credits_required']}."]
    for y in r["years"]:
        lines.append(f"\nYear {y['year']}:")
        if y["passed"]:
            lines.append(f"  Compulsory/major PASSED: {fmt(y['passed'])}")
        if y["registered_now"]:
            lines.append(f"  Compulsory/major registered now (not passed yet): {fmt(y['registered_now'])}")
        if y["failed"]:
            lines.append(f"  Compulsory/major attempted but NOT passed: {fmt(y['failed'])}")
        if y["not_taken"]:
            lines.append(f"  Compulsory/major not taken yet: {fmt(y['not_taken'])}")
        for g in y["groups"]:
            done = len(g["passed"])
            if done >= g["choose_count"]:
                state = "DONE"
            elif done + len(g["registered_now"]) >= g["choose_count"]:
                state = "IN PROGRESS (registered now, not passed yet)"
            else:
                state = "OUTSTANDING"
            detail = []
            if g["passed"]:
                detail.append(f"passed {fmt(g['passed'])}")
            if g["registered_now"]:
                detail.append(f"registered now {fmt(g['registered_now'])}")
            if g["failed"]:
                detail.append(f"failed {fmt(g['failed'])}")
            lines.append(f"  Elective group {g['name']} (choose {g['choose_count']}) {state}: "
                         + ("; ".join(detail) if detail else "nothing taken yet")
                         + f". Options: {', '.join(c for c, n in g['options'])}")
    if r["failed_not_yet_passed"]:
        lines.append(f"\nModules attempted but never passed (any programme): {', '.join(r['failed_not_yet_passed'])}")
    if r["passed_outside_programme"]:
        lines.append(f"Passed modules that are not part of {r['programme_code']} in this handbook: "
                     f"{', '.join(r['passed_outside_programme'])}")
    return "\n".join(lines)

def summarize_programme_list(programme_type, rows):
    if not rows:
        return f"No {programme_type} programmes found."
    lines = [f"{programme_type} programmes:"]
    for code, name, ptype in rows:
        lines.append(f"{code} - {name}")
    return "\n".join(lines)
