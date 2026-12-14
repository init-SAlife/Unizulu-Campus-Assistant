# UNIZULU Campus AI Assistant

A web app for University of Zululand students. It answers questions from the official faculty handbooks, checks a student's registration from an uploaded academic record or proof of registration, and gives walking or driving routes around the KwaDlangezwa campus.

Built with Flask, PostgreSQL, Claude (Anthropic API), NetworkX and Leaflet. Deployed on Render.

![Demo of the AI Assistant, Explorer and Campus Navigator](images/demo.gif)

![AI Assistant answering a question about electives](images/assistant.png)

## What it does

The app has four parts:

- **AI Assistant.** Students ask about modules, electives, credits, prerequisites and admission requirements, and can upload their academic record to check their registration and progress.
- **Programme & Module Explorer.** Browse every programme and module straight from the handbook. Free for everyone, no account needed.
- **Campus Navigator.** Walk, car + walk or car-only routes on campus, with up to 3 alternative routes, road closures and live "parking full" reports from drivers.
- **Admin dashboard.** Usage, users, admin requests, answer feedback and an audit log.

### How a question is answered

1. The student asks, for example, "Which electives can I take in 4BSC21?"
2. Regex and keyword rules find the intent (here `list_electives`) and any programme or module codes. Claude is only asked to classify the question when the rules can't.
3. SQL looks up the facts in the handbook tables for the chosen handbook edition.
4. Claude writes a friendly answer **from those facts only**, so it can't invent module codes or rules.

### How an uploaded record is checked

1. The student uploads an academic record or proof of registration (PDF only, up to 10 MB, downloaded from iEnabler).
2. Only module codes, marks and results are extracted. No names or ID numbers.
3. The app compares them with the handbook: registration checks, module eligibility, academic progress and the impact of failed modules.

## Results

| What | Number |
|---|---|
| Programmes covered | 37 (FSAE mainstream BSc, 4BSC01 to 4BSC37) |
| Modules per handbook edition | 120 |
| Programme–module links | about 1,040 per edition |
| Handbook editions | 2 (2026 handbook, 2023 prospectus) |
| Question types (intents) | 14 (10 handbook lookups + 4 about the student's own record or situation) |
| Campus places on the map | 33 |
| Academic-record extraction, digital iEnabler PDF (local parser) | 34 of 34 modules correct in testing |
| <!-- TODO --> Average answer time | <!-- e.g. 2.1 s --> |
| <!-- TODO --> Students served in the January 2027 pilot | <!-- e.g. 1,200 --> |

## Architecture

```
 Browser (HTML, CSS, vanilla JS, Leaflet)
        |
        v
  Flask app (app.py, Gunicorn on Render)
   |-- chatbot_routes ---> services/Chatbot.py + services/assistant/ --> intents -> SQL -> Claude writes answer
   |-- explorer_routes --> handbook tables (read only)
   |-- navigation_routes -> navigation/ (NetworkX graph from map.osm, process pool, route cache)
   |-- auth_routes ------> services/accounts.py --> 6-digit email codes (Brevo, SMTP backup)
   |-- admin_routes -----> dashboard, audit log
        |
        v
  PostgreSQL (handbooks, users, chats, feedback, parking reports)
```

More detail in [docs/architecture.md](docs/architecture.md).

## Screenshots

| AI Assistant | Programme Explorer |
|---|---|
| ![AI Assistant](images/assistant.png) | ![Explorer](images/explorer.png) |

| Campus Navigator (walking route) | Admin dashboard |
|---|---|
| ![Navigator](images/navigator.png) | ![Admin dashboard](images/admin.png) |

## Key decisions

- **Hybrid instead of RAG.** Handbook facts live in SQL tables, not in text chunks. Rules and SQL find the facts, and Claude only writes the answer. This makes answers exact and cheap, and stops the model from inventing module codes.
- **Every answer names a handbook edition.** Rules change between years, so the bot always says which handbook it used and lets the student switch.
- **Own routing engine.** Instead of running OSRM or Valhalla, routes come from a NetworkX graph built from an OpenStreetMap file of the campus. It's small enough to run inside the web app and supports campus-specific features like drop-off points and parking.
- **Privacy first.** Only codes and results are read from student documents, never names or ID numbers.
- **Email codes instead of passwords alone.** Sign-in needs a 6-digit code, with daily limits and waits to stop abuse.

Full reasons in [docs/design.md](docs/design.md). Problems I hit and how I fixed them are in [docs/challenges.md](docs/challenges.md).

## Project structure

```
Unizulu-Campus-Assistant/
├── app.py                  # starts the app
├── routes/                 # one Flask blueprint per part
│   ├── chatbot_routes.py   # /chat, /upload, chat history
│   ├── explorer_routes.py  # /api/explorer/...
│   ├── navigation_routes.py# /api/route, /api/parking
│   ├── auth_routes.py      # sign-up, sign-in, codes, passwords
│   ├── admin_routes.py     # /admin dashboard data
│   └── admin_sessions.py   # admin sessions and audit log
├── services/
│   ├── Chatbot.py          # answers a question and remembers the chat
│   ├── assistant/          # the AI Assistant's parts, one job per file
│   │   ├── intents.py      #   what a question is about
│   │   ├── handbook_queries.py #   SQL lookups on the handbook
│   │   ├── documents.py    #   reading uploaded PDFs
│   │   ├── answers.py      #   writing the answer
│   │   └── ...             #   editions, registration, student record, summaries...
│   ├── accounts.py         # users, codes, remembered devices
│   ├── guest.py            # guest question limits
│   └── mailer.py           # Brevo email with SMTP backup
├── navigation/
│   ├── campus_graph.py     # builds the walking and driving graph from map.osm
│   ├── route_service.py    # parallel route calculation and cache
│   ├── parking_status.py   # "parking full" reports
│   ├── map.osm             # OpenStreetMap data of the campus
│   └── buildings.json      # campus places
├── database/
│   ├── accounts_schema.sql # users, chats, sign-in tables (created on start)
│   ├── handbook_schema.sql # handbook tables
│   ├── handbook_data.sql   # all handbook rows
│   ├── handbook_2023/      # 2023 prospectus PDF, CSVs, loader
│   └── handbook_2026/      # 2026 handbook PDF, CSVs, loaders
├── static/                 # frontend: HTML, CSS, JS, images
├── templates/admin.html    # admin page (served only after the admin check)
├── scripts/make_admin.py   # make an account an admin
├── sample_documents/       # test documents
├── docs/                   # architecture, design, challenges, code map
└── images/                 # screenshots for this README
```

## How to run it

You need Python 3.12 and PostgreSQL.

1. Clone the repo and go into the folder.
   ```bash
   git clone https://github.com/init-SAlife/Unizulu-Campus-Assistant.git
   cd Unizulu-Campus-Assistant
   ```
2. Create and activate a virtual environment.
   ```bash
   python -m venv venv
   venv\Scripts\activate         # Windows
   source venv/bin/activate      # Mac / Linux
   ```
3. Install the packages.
   ```bash
   pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env` and fill in your database details, `ANTHROPIC_API_KEY` and `FLASK_SECRET_KEY`. Without email settings, sign-in codes are printed in the terminal.
5. Load the handbooks into a new database.
   ```bash
   psql -d your_database -f database/handbook_schema.sql
   psql -d your_database -f database/handbook_data.sql
   ```
6. Start the app.
   ```bash
   python app.py
   ```
7. Open `http://localhost:8000`. The admin dashboard is at `http://localhost:8000/admin`.

To make an account an admin: `python scripts/make_admin.py name@gmail.com`.

To rebuild `buildings.json` from the map: `python -m navigation.campus_graph` (add `--force` to overwrite manual edits).

## API

| Method | Path | What it does |
|---|---|---|
| POST | `/chat` | Ask the AI Assistant a question |
| POST | `/upload` | Upload an academic record or proof of registration |
| POST | `/registration-check` | Check registration against the handbook |
| GET | `/chats`, `/chats/<id>` | List or open saved chats |
| GET | `/handbooks` | Available handbook editions |
| GET | `/api/explorer/search` | Search programmes and modules |
| GET | `/api/explorer/programme/<code>` | A programme's curriculum and admission requirements |
| GET | `/api/explorer/module/<code>` | A module and every programme it's in |
| POST | `/api/route` | Get routes between two places |
| GET | `/api/parking` | Parking places and "full" reports |
| POST | `/api/parking/<id>/status` | Report a parking as full or free |

Sign-in and admin endpoints are under `/auth/...` and `/admin/api/...`.

## Known limits and future improvements

- Only the Faculty of Science, Agriculture and Engineering mainstream BSc handbooks are loaded so far.
- Sign-up only accepts Gmail addresses.
- Uploads must be the PDF downloaded from iEnabler. Photos and scans aren't accepted, because OCR misread marks in testing.
- There are no automated tests yet.

Next I plan to scale the app for January 2027 registration (caching, Haiku for simple steps, a background queue for uploads, load testing) and add every faculty's handbook.

## About

Made by Sanele Philani, Computer Science and Mathematics graduate (University of Zululand, 2026).
