# MMT project instructions

Read `MASTER_PROMPT.md`, `docs/PROJECT_STATUS.md`, `docs/ARCHITECTURE.md`,
and the actual source before changing the project. Files and verified outputs
take precedence over old conversation summaries.

- Explain work in Vietnamese, using cậu–tớ, and guide the student one milestone
  at a time. The group is allowed to use AI but must understand its implementation.
- Target Windows 10/11 for the child device; the parent's phone accesses a web UI.
- Keep implementation small enough for the group to explain. Name architectural
  changes and explain their reason before making them.
- Preserve working code and unrelated changes. Never invent missing source,
  test results, teacher requirements, repository access, or deployment success.
- Distinguish implemented code, locally tested behavior, user-verified Windows
  behavior, and planned functionality in every handover.
- After a completed milestone, update `docs/PROJECT_STATUS.md`, the README's run
  instructions, `docs/CHANGELOG.md`, and `MASTER_PROMPT.md` as appropriate.
- Never commit virtual environments, credentials, personal device records,
  database files, or runtime logs.
- The product is transparent parental control. Do not add hidden monitoring,
  screenshots, message inspection, or arbitrary remote shell execution.
- M1 runs on loopback HTTP only. Authentication, TLS, registration, heartbeat,
  WebSocket, database storage, and Windows enforcement are future milestones.
- For M1 verification: install `requirements-lock.txt`, start Uvicorn, and run
  `python scripts/check_server.py`. Do not describe that check as verification
  of Windows device enforcement, TLS, or an actual child agent. M1 server HTTP
  checks have passed on the user's Windows machine with Python 3.13.13; preserve
  that evidence separately from future device-control tests.
