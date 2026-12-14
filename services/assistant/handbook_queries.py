"""SQL lookups on the handbook tables."""

from .config import conn
from .editions import require_edition


def get_modules_for_programme(programme_code, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT m.module_code, m.module_name, m.credit_value, m.year, m.semester,
               pm.effective_type, pm.elective_group, pm.choose_count
        FROM programme_modules pm
        JOIN modules m ON pm.module_id = m.module_id
        WHERE pm.programme_code = %s AND pm.handbook_edition_id = %s
        ORDER BY m.year, m.semester
    """, (programme_code, require_edition(edition_id)))
    rows = cur.fetchall()
    cur.close()
    return rows

def get_electives_for_programme(programme_code, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT m.module_code, m.module_name, m.year, m.semester,
               pm.elective_group, pm.choose_count
        FROM programme_modules pm
        JOIN modules m ON pm.module_id = m.module_id
        WHERE pm.programme_code = %s AND pm.handbook_edition_id = %s
          AND pm.effective_type = 'Elective'
        ORDER BY m.year, m.semester, pm.elective_group
    """, (programme_code, require_edition(edition_id)))
    rows = cur.fetchall()
    cur.close()
    return rows

def get_majors_compulsory_for_programme(programme_code, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT m.module_code, m.module_name, m.year, m.semester, pm.effective_type
        FROM programme_modules pm
        JOIN modules m ON pm.module_id = m.module_id
        WHERE pm.programme_code = %s AND pm.handbook_edition_id = %s
          AND pm.effective_type IN ('Major', 'Compulsory')
        ORDER BY m.year, m.semester
    """, (programme_code, require_edition(edition_id)))
    rows = cur.fetchall()
    cur.close()
    return rows

def get_module_by_code(module_code, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT module_code, module_name, credit_value, nqf_level, year, semester,
               prerequisite_subjects, corequisite_subjects
        FROM modules WHERE module_code = %s AND handbook_edition_id = %s
    """, (module_code, require_edition(edition_id)))
    row = cur.fetchone()
    cur.close()
    return row

def get_credits_total(programme_code, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT m.year, m.semester, m.credit_value, pm.elective_group, pm.choose_count
        FROM programme_modules pm
        JOIN modules m ON pm.module_id = m.module_id
        WHERE pm.programme_code = %s AND pm.handbook_edition_id = %s
    """, (programme_code, require_edition(edition_id)))
    rows = cur.fetchall()
    cur.close()
    return rows

def get_module_count_data(programme_code, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT m.year, m.semester, pm.elective_group, pm.choose_count
        FROM programme_modules pm
        JOIN modules m ON pm.module_id = m.module_id
        WHERE pm.programme_code = %s AND pm.handbook_edition_id = %s
    """, (programme_code, require_edition(edition_id)))
    rows = cur.fetchall()
    cur.close()
    return rows

def get_programme_by_code(programme_code, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT programme_code, programme_name, programme_type, faculty, departments,
               degree_designator, minimum_duration_years, total_credits_to_graduate,
               intake, readmission_policy
        FROM programme_info WHERE programme_code = %s AND handbook_edition_id = %s
    """, (programme_code, require_edition(edition_id)))
    row = cur.fetchone()
    cur.close()
    return row

def get_programmes_by_type(programme_type, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT programme_code, programme_name, programme_type
        FROM programme_info WHERE programme_type = %s AND handbook_edition_id = %s
        ORDER BY programme_code
    """, (programme_type, require_edition(edition_id)))
    rows = cur.fetchall()
    cur.close()
    return rows

def get_admission_requirements(programme_code, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT subject_name, min_percentage, min_level
        FROM programme_admission_requirements
        WHERE programme_code = %s AND handbook_edition_id = %s
        ORDER BY id
    """, (programme_code, require_edition(edition_id)))
    rows = cur.fetchall()
    cur.close()
    return rows

def get_minimum_credits_for_admission(programme_code, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT minimum_credits_for_admission
        FROM programme_info
        WHERE programme_code = %s AND handbook_edition_id = %s
    """, (programme_code, require_edition(edition_id)))
    row = cur.fetchone()
    cur.close()
    return row[0] if row else None

def get_module_info_in_programme(programme_code, module_code, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT m.year, m.credit_value, pm.effective_type, pm.elective_group, pm.choose_count
        FROM programme_modules pm
        JOIN modules m ON pm.module_id = m.module_id
        WHERE pm.programme_code = %s AND m.module_code = %s AND pm.handbook_edition_id = %s
    """, (programme_code, module_code, require_edition(edition_id)))
    row = cur.fetchone()
    cur.close()
    return row

def get_programme_curriculum(programme_code, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT m.module_code, m.module_name, m.credit_value, m.year, m.semester,
               COALESCE(pm.expected_year, m.year) AS effective_year,
               pm.effective_type, pm.elective_group, pm.choose_count
        FROM programme_modules pm
        JOIN modules m ON pm.module_id = m.module_id
        WHERE pm.programme_code = %s AND pm.handbook_edition_id = %s
        ORDER BY effective_year, m.semester, m.module_code
    """, (programme_code, require_edition(edition_id)))
    rows = cur.fetchall()
    cur.close()
    return rows

def get_elective_group_options(programme_code, elective_group, effective_year, *, edition_id):
    cur = conn.cursor()
    cur.execute("""
        SELECT m.module_code, m.module_name, pm.choose_count
        FROM programme_modules pm
        JOIN modules m ON pm.module_id = m.module_id
        WHERE pm.programme_code = %s AND pm.elective_group = %s
          AND COALESCE(pm.expected_year, m.year) = %s AND pm.handbook_edition_id = %s
        ORDER BY m.module_code
    """, (programme_code, elective_group, effective_year, require_edition(edition_id)))
    rows = cur.fetchall()
    cur.close()
    return rows

def get_all_known_module_codes(edition_id=None):
    # All module codes in one handbook edition, or across every edition if edition_id is None.
    cur = conn.cursor()
    if edition_id is not None:
        cur.execute("SELECT DISTINCT module_code FROM modules WHERE handbook_edition_id = %s", (edition_id,))
    else:
        cur.execute("SELECT DISTINCT module_code FROM modules")
    codes = {r[0] for r in cur.fetchall()}
    cur.close()
    return codes
