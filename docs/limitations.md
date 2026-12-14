# Known limits and future improvements

The app works, but it is not finished. This page lists the gaps I know about and what I plan to do about each one.

## Coverage

### Only one faculty
Only the Faculty of Science, Agriculture and Engineering mainstream BSc programmes (4BSC01 to 4BSC37) are loaded, from the 2026 handbook and the 2023 prospectus.
**Next:** add a `faculty` column to `handbook_editions`, write one general loader for all handbooks with a manual review step, and add a faculty filter to the Explorer.

### Campus places
`buildings.json` has 33 places, and some names have typos or duplicates.
**Next:** clean the names, add aliases (e.g. "B Hall"), photos, wheelchair access and opening hours, and add missing places such as lecture venues, Financial Aid and registration venues.

## Scaling for registration

The app is being upgraded so thousands of students can use it during January 2027 registration.

### Model cost
Every answer uses Claude, even for simple facts like credits.
**Next:** templates for simple lookups (no model call), a smaller model (Claude Haiku) for classifying questions and chat titles, and a Redis cache for repeated handbook answers. Personal answers are never cached.

### Uploads block the server
Document extraction runs inside the web request.
**Next:** a background job queue for uploads, with the page checking the job status.

### One server, in-memory state
Some state (guest limits, route cache) lives in memory, which breaks with more than one server.
**Next:** move it to Redis and run 2 instances behind Render's load balancer.

### Database connections
Each Gunicorn worker can open up to 11 connections.
**Next:** smaller pools per worker, and never hold a connection while waiting for a model.

### What happens when Claude is down
If the Claude API can't be reached, the student gets an error.
**Next:** a clear "try again shortly" message and template answers as a fallback.

## Code quality

### No automated tests
**Next:** a golden set of 100 questions and 10 sample documents with pytest, and a load test (Locust) of 1,000 students in an hour before registration.

### One very large file
`services/Chatbot.py` is about 2,700 lines.
**Next:** split it into intent detection, handbook queries, document extraction and answer writing.

### Model name in the code
The Claude model name is hard-coded.
**Next:** a setting per job (classify, titles, answers, extraction) in `.env`.

## Accounts and privacy

### Gmail only
Sign-up only accepts Gmail addresses.
**Next:** allow UniZulu staff and student email addresses.

### Saving academic data
Extracted results are kept in the chat.
**Next:** let students choose whether to save their academic data, with "don't save" as the default (POPIA).

### Correcting extractions
**Next:** show the student what was read from their document and let them correct it before it's used.
