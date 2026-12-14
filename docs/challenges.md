# Challenges and fixes

Problems I ran into while building this project, what caused them, and how I fixed them.

<!-- TODO: add your own stories here. The best entries are problems you remember fighting with. -->

## AI Assistant

### 1. Turning PDF handbooks into tables
**Problem:** The handbooks are long PDFs with tables split across pages, elective groups written in different styles, and prerequisites in free text.
**Fix:** I wrote a loader for each handbook that extracts programmes, modules, admission requirements and programme–module links into CSV files, checked them, and loaded them into PostgreSQL.
**Lesson:** Most of the work in a data-driven chatbot is in the data, not the model.

### 2. Stopping the model from inventing codes
**Problem:** A language model asked about a programme can write a believable module code that doesn't exist.
**Fix:** The model never answers from its own knowledge. SQL finds the facts first, and the model only rewrites that summary in friendly words.
**Lesson:** Give the model the facts, don't ask it for them.

### 3. Elective groups
**Problem:** "Choose 1 from Group A" and "choose 2 from Group B" can't be stored as a simple list of modules.
**Fix:** `programme_modules` stores the type (Compulsory, Major or Elective), the elective group and `choose_count`, so the bot can say exactly how many to pick from which group.

## Document extraction

<!-- Before publishing: add the 20 pt filter to _pdfplumber_extract_text in Chatbot.py (it's in upload_tester/extractor.py). -->
### 4. A watermark mixed into the text
**Problem:** On a watermarked academic record, pdfplumber read the large diagonal "SAMPLE" letters together with the real text, giving words like "OCALCULUS 1".
**Fix:** The watermark letters are much bigger than the real text, so the backup reader drops every character larger than 20 pt before reading.

<!-- Before publishing: apply fix-annual-result-year.patch, or this entry isn't true yet. -->
### 5. Annual results on the wrong year
**Problem:** The iEnabler academic record prints "Annual Result" above the year it belongs to. The parser attached each annual result to the year before, so a student's "NOT PROMOTED: REPEAT YEAR" showed on the wrong year.
**Fix:** An annual result that directly follows a "Qualification" line is now held and attached to the next year.
**Lesson:** Test parsers on real documents with tricky cases: re-exams, cancelled modules, page breaks.

## Campus Navigator

### 6. Many students asking for routes at once
**Problem:** Route calculation is CPU work. During registration, many requests at once would block the web server.
**Fix:** Routes are calculated in a process pool with a cache. If the pool is full, the student gets a "server busy" message instead of a frozen page.

### 7. Bad GPS and students off campus
**Problem:** Phone GPS can be far off, or the student may not be on campus at all.
**Fix:** Points too far from any path are handled separately, and the app tells the student instead of drawing a wrong route.

## Accounts

### 8. Code emails being abused
**Problem:** Anyone could ask for sign-in codes for any email address again and again.
**Fix:** Limits of 5 code emails per address per day, 2 minutes between them, and a limit per IP address. The page shows how many are left and counts down the wait.
