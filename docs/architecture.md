# Architecture

This page shows how the parts of the app fit together and how a request moves through it. For why it is built this way, see [design.md](design.md).

## One app, four parts

Everything runs in one Flask app (`app.py`). Each part has its own blueprint in `routes/` and its logic in `services/` or `navigation/`.

```
                       Browser
         (static/index.html, vanilla JS, Leaflet map)
                          |
                          v
            Flask app (app.py) on Gunicorn, Render
   +-----------+-----------+-------------+-----------+----------+
   | chatbot   | explorer  | navigation  | auth      | admin    |
   | _routes   | _routes   | _routes     | _routes   | _routes  |
   +-----+-----+-----+-----+------+------+-----+-----+----+-----+
         |           |            |            |          |
   services/         |      navigation/   services/       |
   Chatbot.py +      |      campus_graph  accounts.py     |
   assistant/        |      route_service mailer.py       |
     |   |           |                       |            |
     |   +-> Claude  |      parking_status   |            |
     |      (API)    |            |          +-> Brevo /  |
     v               v            v              SMTP     v
   +-----------------------------------------------------------+
   |                     PostgreSQL (Render)                    |
   |  handbook tables | users, chats, codes | feedback, audit   |
   |                  | parking reports     |                   |
   +-----------------------------------------------------------+
```

## The handbook data

Each handbook is loaded once from CSV files (made from the PDF) into these tables:

| Table | What it holds |
|---|---|
| `handbook_editions` | One row per handbook (2026 handbook = edition 1, 2023 prospectus = edition 2) |
| `programme_info` | Programme name, faculty, duration, type |
| `programme_admission_requirements` | Subjects and levels needed to get in |
| `modules` | Code, name, credits, NQF level, year, semester, prerequisites |
| `programme_modules` | Which modules belong to which programme: Compulsory, Major or Elective, with elective groups and how many to choose |

Every query filters by `handbook_edition_id`, so the two editions never mix.

## Inside the AI Assistant

`services/Chatbot.py` ties the AI Assistant together: it answers a question, remembers the chat and runs terminal test mode (`python services/Chatbot.py`). The work is done by small files in `services/assistant/`, each with one job:

| File | Job |
|---|---|
| `config.py` | Database connection, Claude client, shared settings |
| `editions.py` | Choosing, finding and switching handbook editions |
| `intents.py` | Working out what a question is about: codes, keywords, names, Claude fallback |
| `handbook_queries.py` | SQL lookups on the handbook tables |
| `registration.py` | Checking a registration against the handbook |
| `student_record.py` | The student's own history: eligibility, progress, failure impact |
| `documents.py` | Reading uploaded PDFs |
| `suggestions.py` | Follow-up suggestions and yes/no replies |
| `summaries.py` | Turning SQL rows into short fact summaries |
| `answers.py` | Sending each intent to its lookup and writing the answer |
| `context.py` | What a chat remembers, and chat titles |

Imports only go one way, so there are no circular imports:

```
config -> editions / intents -> handbook_queries -> registration / student_record / documents
       -> suggestions / summaries -> answers -> Chatbot.py
```

Every function is listed in [assistant-code-map.md](assistant-code-map.md).

## How one question moves through the AI Assistant

```
 "Which electives can I take in 4BSC21?"
        |
        v
 1. Detect intent        regex + keywords -> list_electives, programme 4BSC21
        |                (Claude classifies only if the rules can't)
        v
 2. Pick the edition     from the chat, or ask the student
        |
        v
 3. SQL lookup           programme_modules WHERE programme_code = '4BSC21'
        |                AND effective_type = 'Elective' AND handbook_edition_id = 1
        v
 4. Summarise facts      a short text summary of the rows
        |
        v
 5. Claude writes        a friendly answer using only that summary
        |
        v
    Answer + chat saved in PostgreSQL
```

## How an uploaded document moves through

```
 Upload (PDF only, max 10 MB; images are refused)
        |
        v
 Claude reads codes, marks and results only (no names or IDs)
        |  if that fails
        v
 Backup: pdfplumber reads the PDF's own text, marked low confidence
        |  if the PDF has no text (a scan or photo saved as PDF)
        v
 "I couldn't read that document" + ask for the original PDF from iEnabler
        |
        v  (when it worked)
 Extracted data saved in the chat's context
        |
        v
 Checked against the handbook: registration, eligibility, progress, failure impact
```

## The Campus Navigator

1. `campus_graph.py` reads `map.osm` (OpenStreetMap data of the campus) and builds walking and driving graphs with NetworkX.
2. The browser sends a start, an end and a mode (walk, car + walk, car only) to `/api/route`.
3. `route_service.py` works out the shortest route and up to 2 clearly different alternatives in a process pool, so many students can get routes at once. Results are cached.
4. Points the student marks as closed are avoided, and parkings reported full (`parking_status.py`) are skipped.
5. The browser draws the route on a Leaflet map and follows the student's GPS.

## Accounts and sign-in

- Sign-up and sign-in both end with a 6-digit code sent by email (Brevo first, SMTP as the backup).
- "Remember this device" skips the code for 5 days (students) or 1 day (admins).
- Limits: 5 code emails per address per day, 2 minutes between them, 10 minutes to use a code and 5 wrong tries.
- Guests can ask a few questions a day without an account.
