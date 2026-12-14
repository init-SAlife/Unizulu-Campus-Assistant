"""Reading proof of registration and academic records (Claude vision + local fallbacks)."""

import os
import re
import base64

from .config import CLAUDE_MODEL, _parse_json_reply, client, extract_text
from .intents import MODULE_CODE_PATTERN


POR_EXTRACTION_PROMPT = """Extract ONLY the following from this proof-of-registration document:
- qualification/programme code (e.g. 4BSC21)
- for each row in the module table: the subject code, and whether it's cancelled (the Cancel column, Y or N)

Do NOT extract, transcribe, or repeat: ID number, student name, banking
details, outstanding balance, or any other field. If those appear in the
document, ignore them completely -- do not include them in the output
even if visible.

Return ONLY this JSON object, no other text, no markdown fences:
{"programme_code": string or null, "modules": [{"module_code": string, "is_cancelled": boolean}]}

If a field isn't clearly legible, use null for that field rather than guessing."""

ACADEMIC_RECORD_EXTRACTION_PROMPT = """Extract academic record data from this document.

IMPORTANT: A single document may cover ONE academic year or SEVERAL --
some records show one year per file, others show a student's entire
history (e.g. 2023 through 2026) in a single file. Look through the
WHOLE document and identify every distinct academic year present,
however many there are. Do not stop after the first year you find.

For EACH academic year found, extract:
- the academic year (e.g. 2024) and its overall annual result if shown (e.g. "PR - PROMOTED TO NEXT LEVEL", "FY - NOT PROMOTED: REPEAT YEAR")
- for each module block under that year: subject code, academic period (e.g. Semester 1, Re-exam), year mark, final mark, and result exactly as printed (e.g. PASS, PASS WITH MERIT, FAIL SUBMINIMUM ON EXAMINATION, FAIL RE-EXAM ALLOWED, ABSENT FROM EXAMINATION, or a note that the subject was cancelled)

If the same module appears more than once under the same year (e.g. an
original attempt and a re-exam), include BOTH as separate entries rather
than only the final one -- do not silently drop or merge them.

Do NOT extract, transcribe, or repeat: student name, ID number, or any
other identifying field. If those appear in the document, ignore them
completely.

Return ONLY this JSON object, no other text, no markdown fences:
{"years": [
  {"academic_year": integer or null, "annual_result_code": string or null, "annual_result_description": string or null,
   "modules": [{"module_code": string, "academic_period": string or null, "year_mark": integer or null, "final_mark": integer or null, "result": string or null}]}
]}

If a field isn't clearly legible, use null for that field rather than guessing."""

# Document extraction: proof of registration and academic record uploads.
# Extracted results are cached on `context` for the rest of the session

def _read_file_as_base64(path):
    with open(path, "rb") as f:
        return base64.standard_b64encode(f.read()).decode("utf-8")

def _guess_media_type(path):
    ext = os.path.splitext(path)[1].lower()
    return {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".png": "image/png",
    }.get(ext, "application/octet-stream")

def _claude_extract_document(file_path, prompt, max_tokens=1500):
    # Sends a PDF or image directly to Claude for structured extraction.
    media_type = _guess_media_type(file_path)
    data = _read_file_as_base64(file_path)
    block_type = "document" if media_type == "application/pdf" else "image"

    last_error = None
    for attempt in range(2):
        text_prompt = prompt if attempt == 0 else (
            prompt + "\n\nYour previous reply could not be read as JSON. Reply with the "
                     "JSON object ONLY -- start with { and end with }, no other text."
        )
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=max_tokens,
            messages=[{
                "role": "user",
                "content": [
                    {"type": block_type, "source": {"type": "base64", "media_type": media_type, "data": data}},
                    {"type": "text", "text": text_prompt},
                ],
            }],
        )
        if getattr(response, "stop_reason", None) == "max_tokens":
            # a cut-off reply is never valid JSON -- retrying the same limit won't help
            raise ValueError(f"Claude's reply was cut off at max_tokens={max_tokens}; "
                             "the document needs a higher limit")
        try:
            return _parse_json_reply(extract_text(response))
        except ValueError as e:
            last_error = e
            print(f"[extract] attempt {attempt + 1} for {file_path} gave unreadable output: {e}")
    raise last_error

def _pdfplumber_extract_text(file_path):
    # Returns extracted text if this PDF has a real text layer, or None if it's essentially
    # empty -- a scanned/photographed PDF
    import pdfplumber
    text = ""
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            text += (page.extract_text() or "") + "\n"
    return text if len(text.strip()) >= 20 else None

def _parse_por_text_fallback(text):
    # Best-effort regex parse of raw POR text -- only reached when Claude's own extraction call
    # failed.
    modules = []
    for line in text.splitlines():
        m = MODULE_CODE_PATTERN.search(line.upper())
        if not m:
            continue
        code = m.group(1)
        rest = line.upper().split(code, 1)[-1][:20]
        is_cancelled = bool(re.search(r"\bY\b", rest))
        modules.append({"module_code": code, "is_cancelled": is_cancelled})
    return {"programme_code": None, "modules": modules}

# Backup-parser patterns for academic records.
AR_YEAR_HEADER = re.compile(
    r"^\s*(?:academic\s+)?(?:year|period)\s*(?:of\s+study)?\s*[:\-]?\s*((?:19|20)\d{2})\b"
    r"|^\s*((?:19|20)\d{2})\s*(?:academic\s+year)?\s*$",
    re.IGNORECASE)

AR_ANNUAL_RESULT = re.compile(r"annual\s+result\s*[:\-]?\s*(.+)", re.IGNORECASE)

AR_YEAR_IN_ANNUAL_LINE = re.compile(r"\byear\s*[:\-]?\s*((?:19|20)\d{2})\b", re.IGNORECASE)

AR_PERIOD = re.compile(
    r"\b(semester\s*[12]|first\s+semester|second\s+semester|year\s+module|full\s+year|"
    r"re-?\s*exam(?:ination)?|supplementary(?:\s+exam(?:ination)?)?|special\s+exam(?:ination)?|"
    r"block\s*\d|term\s*\d|quarter\s*\d)\b", re.IGNORECASE)

AR_YEAR_MARK = re.compile(r"\byear\s*mark\s*[:\-]?\s*(\d{1,3})\b", re.IGNORECASE)

AR_FINAL_MARK = re.compile(r"\b(?:final|exam(?:ination)?)\s*mark\s*[:\-]?\s*(\d{1,3})\b", re.IGNORECASE)

AR_RESULT_LABEL = re.compile(r"(?<![A-Za-z])(?<!annual )(?<!annual\s)result\s*[:\-]\s*(.+)", re.IGNORECASE)

AR_RESULT_PHRASE = re.compile(
    r"\b(pass(?:ed)?(?:\s+with\s+(?:merit|distinction))?|"
    r"fail(?:ed)?(?:[\s\-:]+(?:subminimum|sub-minimum|re-?\s*exam|supplementary|on|allowed|examination|exam|not|admitted|year|mark|\w+)){0,6}|"
    r"absent(?:\s+from\s+exam(?:ination)?)?|"
    r"(?:subject\s+)?cancell?ed(?:\s+by\s+\w+)?|"
    r"exempt(?:ed|ion)?|credit\s+granted|deferred(?:\s+exam(?:ination)?)?|incomplete|"
    r"not\s+admitted(?:\s+to\s+exam(?:ination)?)?)\b",
    re.IGNORECASE)

def _clean_result(text):
    return re.sub(r"\s+", " ", text).strip(" .,:;-").upper() or None

def _parse_academic_record_text_fallback(text):
    # Best-effort parse of raw academic record text (fallback tier only -- used when Claude's
    # extraction fails; still less reliable than Claude
    years = []
    current_year = None
    current_module = None

    def year_entry(y):
        for entry in years:
            if entry["academic_year"] == y:
                return entry
        entry = {"academic_year": y, "annual_result_code": None,
                 "annual_result_description": None, "modules": []}
        years.append(entry)
        return entry

    def finish_module():
        nonlocal current_module
        if current_module is None:
            return
        chunk = " ".join(current_module.pop("_lines"))
        m = current_module
        after_code = chunk.split(m["module_code"], 1)[-1]

        period = AR_PERIOD.search(chunk)
        if period:
            m["academic_period"] = re.sub(r"\s+", " ", period.group(1)).title()

        labelled = AR_RESULT_LABEL.search(chunk)
        if labelled:
            phrase = AR_RESULT_PHRASE.search(labelled.group(1))
            m["result"] = _clean_result(phrase.group(1) if phrase else labelled.group(1)[:60])
        else:
            phrase = AR_RESULT_PHRASE.search(after_code)
            if phrase:
                m["result"] = _clean_result(phrase.group(1))
        if m["result"] and "CANCEL" in m["result"]:
            m["result"] = "CANCELLED"

        ym = AR_YEAR_MARK.search(chunk)
        fm = AR_FINAL_MARK.search(chunk)
        if ym:
            m["year_mark"] = int(ym.group(1))
        if fm:
            m["final_mark"] = int(fm.group(1))

        no_marks_expected = bool(m["result"]) and any(
            w in m["result"] for w in ("CANCEL", "ABSENT", "EXEMPT", "CREDIT", "DEFERRED", "NOT ADMITTED"))
        if not ym and not fm and not no_marks_expected:
            # table layout: marks are the bare numbers between the period and the result
            rest = after_code
            p_in_rest = AR_PERIOD.search(rest)
            if p_in_rest:
                rest = rest[p_in_rest.end():]
            phrase = AR_RESULT_PHRASE.search(rest)
            between = rest[:phrase.start()] if phrase else rest
            nums = [int(n) for n in re.findall(r"(?<![\w.])(\d{1,3})(?![\w.%])", between)
                    if 0 <= int(n) <= 100]
            if len(nums) >= 2:
                m["year_mark"], m["final_mark"] = nums[-2], nums[-1]
            elif len(nums) == 1:
                m["final_mark"] = nums[0]

        target = year_entry(m.pop("_year"))
        target["modules"].append(m)
        current_module = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        annual = AR_ANNUAL_RESULT.search(line)
        header = AR_YEAR_HEADER.search(line)
        if header or annual:
            y = None
            if header:
                y = int(header.group(1) or header.group(2))
            elif annual:
                ym = AR_YEAR_IN_ANNUAL_LINE.search(line)
                y = int(ym.group(1)) if ym else None
            if y is not None:
                finish_module()
                current_year = y
                year_entry(y)
            if annual and current_year is not None:
                finish_module()
                desc = re.sub(r"\s+year\s*[:\-]?\s*(?:19|20)\d{2}\b.*$", "", annual.group(1),
                              flags=re.IGNORECASE).strip()
                entry = year_entry(current_year)
                entry["annual_result_description"] = desc
                code_m = re.match(r"([A-Z]{1,4})\s*[-:]", desc)
                if code_m:
                    entry["annual_result_code"] = code_m.group(1)
            # a header line can also carry a module (rare) -- fall through only if so
            if not MODULE_CODE_PATTERN.search(line.upper()):
                continue

        codes = MODULE_CODE_PATTERN.findall(line.upper())
        if codes and current_year is not None:
            # every module code starts a new entry; several codes on one
            # line (a dense table row per module) are split between them
            upper = line.upper()
            positions = [upper.index(c) for c in codes]
            for i, code in enumerate(codes):
                finish_module()
                end = positions[i + 1] if i + 1 < len(codes) else len(line)
                current_module = {"module_code": code, "academic_period": None, "year_mark": None,
                                  "final_mark": None, "result": None,
                                  "_year": current_year, "_lines": [line[positions[i]:end]]}
        elif current_module is not None:
            current_module["_lines"].append(line)

    finish_module()
    return {"years": [y for y in years if y["modules"] or y["annual_result_description"]]}

def extract_document_with_fallback(file_path, prompt, parser_fallback, max_tokens=1500):
    # Tries Claude first, then the PDF's own text layer (pdfplumber). Only PDFs are accepted; a
    # scanned PDF has no text layer, so if Claude can't read it either, it counts as failed.
    try:
        data = _claude_extract_document(file_path, prompt, max_tokens=max_tokens)
        return data, "ok"
    except Exception as e:
        print(f"[extract] Claude extraction failed for {file_path}: {e}")

    text = _pdfplumber_extract_text(file_path)

    if not text or len(text.strip()) < 10:
        return None, "failed"

    return parser_fallback(text), "low_confidence"

def get_cached_document(context, doc_type):
    return context.get("documents", {}).get(doc_type)

def cache_document(context, doc_type, data):
    context.setdefault("documents", {})[doc_type] = data

def extract_proof_of_registration(file_paths, context=None):
    # Extracts a proof of registration from one or more files.
    context = context if context is not None else {}

    all_modules, failed_files, low_confidence_files = [], [], []
    programme_code = None

    for path in file_paths:
        data, status = extract_document_with_fallback(
            path, POR_EXTRACTION_PROMPT, _parse_por_text_fallback
        )
        # a call can succeed mechanically (no exception, valid JSON) while still extracting
        # nothing meaningful
        if data is None or (not data.get("programme_code") and not data.get("modules")):
            failed_files.append(path)
            continue
        if status == "low_confidence":
            low_confidence_files.append(path)
        if data.get("programme_code"):
            programme_code = data["programme_code"]
        all_modules.extend(data.get("modules", []))

    result = {"programme_code": programme_code, "modules": all_modules, "failed_files": failed_files,
              "extraction_status": "low_confidence" if low_confidence_files else "ok"}
    if not failed_files:
        cache_document(context, "proof_of_registration", result)
    return result

def extract_academic_record(file_paths, context=None):
    # Extracts an academic record from one or more files.
    context = context if context is not None else {}

    years, failed_files, low_confidence_files = [], [], []

    for path in file_paths:
        data, status = extract_document_with_fallback(
            path, ACADEMIC_RECORD_EXTRACTION_PROMPT, _parse_academic_record_text_fallback,
            max_tokens=16000,  # a multi-year record (every module, re-exams, cancellations) needs a lot of room
        )
        # same reasoning as extract_proof_of_registration: a mechanically
        # successful call that extracted zero years is still a real failure
        if data is None or not data.get("years"):
            failed_files.append(path)
            continue
        if status == "low_confidence":
            low_confidence_files.append(path)
        years.extend(data["years"])

    result = {"years": years, "failed_files": failed_files,
              # "ok" = read by Claude; "low_confidence" = the backup parser
              # was used for at least one file, so the record may be incomplete
              "extraction_status": "low_confidence" if low_confidence_files else "ok"}
    if not failed_files:
        cache_document(context, "academic_record", result)
    return result

def build_academic_record_passes(academic_record):
    # Turns an extracted academic record into the flat set of module codes with a confirmed
    # PASS-prefixed result
    passes = set()
    for year in academic_record.get("years", []):
        for module in year.get("modules", []):
            result = (module.get("result") or "").strip().upper()
            code = re.sub(r"\s+", "", str(module.get("module_code") or "")).upper()
            if code and result.startswith("PASS"):
                passes.add(code)
    return passes

def validate_extracted_modules(modules, known_module_codes):
    # Checks each extracted module code against the real modules table.
    valid, unrecognised = [], []
    for m in modules:
        code = (m.get("module_code") or "").upper()
        if code in known_module_codes:
            valid.append(m)
        else:
            unrecognised.append(m)
    return valid, unrecognised
