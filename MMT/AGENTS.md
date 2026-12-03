# MMT project instructions — checkpoint 0.6.0

Read `docs/PROJECT_STATUS.md`, `README.md`, `MASTER_PROMPT.md`,
`docs/ARCHITECTURE.md` and relevant source before editing. Verified source and
test results take precedence over old chat summaries.

## User's current instructions

- Explain in Vietnamese, using cậu–tớ. This is a Computer Networks coursework;
  AI is permitted, and the group must understand its code and network protocols.
- Continue practical implementation without manual-test/confirmation gates.
  Run suitable automated checks and report native Windows gaps honestly.
- After each completed milestone, report implemented work, remaining work and
  a justified approximate percentage. Use the weighted checklist in PROJECT_STATUS.
- **Deliver a ZIP; the user updates their Windows checkout and pushes. Do not
  connect/write to GitHub directly.** No remote push is implied by a local commit.
- The user explicitly requested the final handover now. Keep the full master
  prompt in **both MASTER_PROMPT.md and the README details block**, synchronized.
- Preserve working features. Omit unfinished changes from a delivery and record
  the next task. Do not promise bug-free software from passing fixture tests.
- No subagent/delegation requirement is present.

## Scope and safeguards

Target child Windows 10/11; the parent's phone uses the web dashboard.
Current branch: LocalSystem service and a visible tray in the user session; see docs/NGHIEM_THU.md for the scope of verification.
Keep manual demo and Windows identities/databases separate.

No covert monitoring, screenshots, keystroke/message/content collection,
HTTPS decryption or arbitrary remote shell. App identity uses executable
path and SHA-256; **no publisher/Authenticode verification** yet.
No automatic OS DNS/firewall/root-certificate changes.

Enforcement is opt-in with a visible 30-second desktop notice, a local relief
button, fixed operations and durable results. Persist requested before native
calls, never replay a possibly executed operation after restart, and observe
Windows/process state before claiming confirmed success. Do not close protected
OS/agent/browser/terminal/editor processes or arbitrary server-supplied PIDs.
This lab is bypassable; do not describe it as tamper-resistant.

## Architecture and verification

FastAPI/Uvicorn, SQLite WAL, vanilla HTML/CSS/JS. HTTP loopback default;
optional TLS LAN and authenticated WebSocket wakeup with HTTP heartbeat fallback.
DNS uses real UDP/TCP sockets and dnspython parsing. Only requests routed through
the proxy are filtered; agent/catalog/domains.csv supplies six coursework categories.

Use `python scripts/verify.py` for automated regression, preferably in a fresh
environment installed from requirements-lock.txt. It uses temporary databases
and fake native actions. Node is optional for DOM-stub checks.
The saved evidence is Linux/Python 3.12.14: 100 unit tests plus 37 HTTP/network
groups; the five M1 checks are included in M2's 11 groups. Browser layout,
phone/CA/firewall and native Windows 0.4+ operations remain unverified.

Do not commit runtime data, credentials, certificate private keys, virtual
environments, test logs or generated ZIPs. Update current documentation with
source changes. Historical M1–0.5 docs are explicitly marked historical.
