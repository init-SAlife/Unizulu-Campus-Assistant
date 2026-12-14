# Design decisions

This page explains the main choices I made and why. For how the parts connect, see [architecture.md](architecture.md).

## 1. The problem

Every year, students at the University of Zululand have to work out which modules to register for from long PDF handbooks. The rules are hard to follow: compulsory modules, majors, elective groups where you must choose a set number, prerequisites, and credits needed to graduate. Mistakes cost a semester. The campus is also big, and first-year students struggle to find venues during registration week.

The goal: **give students exact, handbook-based answers about their own programme, check their registration from their own documents, and help them find their way on campus.**

## 2. Hybrid instead of RAG

The common way to build a document chatbot is RAG: cut the handbook into text chunks, find the chunks closest to the question, and let the model answer from them. I didn't do that, because handbook questions need exact answers:

- "How many electives must I choose in Year 2?" needs the `choose_count` of an elective group, not a paragraph that looks similar.
- A module code that is wrong by one digit is a different module.
- The same programme has different rules in the 2023 and 2026 editions.

So the handbook lives in SQL tables, and a question goes through four steps:

1. **Rules first.** Regex finds programme codes (like `4BSC21`) and module codes (like `4CPS231`), and keyword rules find the intent. This is free and instant.
2. **Claude only as a fallback** to classify questions the rules can't.
3. **SQL** gets the exact facts.
4. **Claude writes the answer from those facts only.**

Result: answers are exact, the model can't invent codes or rules, and most of the work costs nothing.

## 3. Every answer names a handbook edition

Rules change between years. The bot always uses one edition per chat, says which one in the answer, and lets the student switch ("use the 2023 prospectus"). Every SQL query filters by edition, so the two never mix.

## 4. Reading student documents

Students can upload an academic record or proof of registration. Design rules:

- **Extract only what's needed:** module codes, marks, results and annual results. Never names, student numbers or ID numbers.
- **PDF only, with a backup:** students upload the PDF they download from iEnabler. If the main reader fails, pdfplumber reads the PDF's own text and the result is marked low confidence. Photos and scans are refused, because reading them with OCR was too unreliable: in testing it read a mark of 80 as 30 without any warning (see [challenges.md](challenges.md)).
- **Keep it in the chat,** so later questions ("can I take 4CPS311 next year?") can use it without uploading again.

## 5. Own routing engine

I didn't run a routing server like OSRM or Valhalla. A university campus is small, so a NetworkX graph built from an OpenStreetMap file fits easily in memory and runs inside the web app. Building my own also let me add campus-specific features:

- **car + walk:** drive to a drop-off point or parking, then walk
- **up to 3 clearly different routes,** none more than 60% longer than the shortest
- **road closures** marked by the student
- **"parking full" reports** from drivers, so the next route skips that parking

Route calculations run in a process pool with a cache, so many students can ask at once without slowing the web server.

## 6. Accounts and abuse limits

- **Email codes:** sign-in needs a 6-digit code as well as the password. "Remember this device" keeps it convenient.
- **Limits** on code emails per day and per IP address stop someone from spamming a student's inbox or the email budget.
- **Guests** can try a few questions a day, so the app is useful before signing up but can't be abused.
- **Admins** are approved by an existing admin, and their actions are written to an audit log.

## 7. Small files, one job each

The AI Assistant started as one file of about 2,700 lines. It is now split into small files in `services/assistant/`, each with one job, and `Chatbot.py` ties them together. Two rules keep this safe:

- **Imports go one way.** Helper files never import `Chatbot.py`, so there are no circular imports.
- **The rest of the app didn't change.** `Chatbot.py` still offers every name it used to (`Chatbot.answer_question`, `Chatbot.conn` and so on), so the routes and scripts work as before.

## 8. Plain frontend

The frontend is HTML, CSS and vanilla JavaScript, with Leaflet for the map. There's no build step, so it's easy to change and loads fast on mobile data.
