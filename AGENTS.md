# MMT project instructions — checkpoint 0.7.0 / OGK phase 2.1

Read `docs/PROJECT_STATUS.md`, `README.md`, `MASTER_PROMPT.md`,
`docs/ARCHITECTURE.md` and relevant source before editing. Verified source and
test results take precedence over old chat summaries.

## User's current instructions

- Explain in Vietnamese, using cậu–tớ. This is a Computer Networks coursework;
  AI is permitted, and the group must understand its code and network protocols.
- Latest user gate: phase 2 has stages 2.1–2.4. Stage 2.1 is implemented;
  STOP for user confirmation before 2.2. At each stage run the full suite, update
  docs/GAP_ANALYSIS.md, list changed files and deliver ZIP. Report native gaps honestly.
- Report completed scope and remaining work. The old 79/100 checklist is not
  a completion score for the DOCX rubric; use GAP_ANALYSIS and current PROJECT_STATUS.
- **Deliver a ZIP; the user updates their Windows checkout and pushes. Do not
  connect/write to GitHub directly.** No remote push is implied by a local commit.
- The user explicitly requested the final handover now. Keep the full master
  prompt in **both MASTER_PROMPT.md and the README details block**, synchronized.
- Preserve working features. Omit unfinished changes from a delivery and record
  the next task. Do not promise bug-free software from passing fixture tests.
- No subagent/delegation requirement is present.

## Scope and safeguards

Target child Windows 10/11; the parent's phone uses the web dashboard.
The current implementation is a user-session agent, not a Windows Service.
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

FastAPI/Uvicorn, SQLite WAL, vanilla HTML/CSS/JS. Explicit development HTTP loopback;
optional TLS LAN and authenticated WebSocket wakeup with HTTP heartbeat fallback.
DNS uses real UDP/TCP sockets and dnspython parsing. Only requests routed through
the proxy are filtered; no global categorization dataset is bundled. Policy is now versioned/HMAC,
  credentials rotate and RBAC/ownership is enforced. See docs/PHASE_2_1.md.

Use `python scripts/verify.py` for automated regression, preferably in a fresh
environment installed from requirements-lock.txt. It uses temporary databases
and fake native actions. Node is optional for DOM-stub checks.
The saved evidence is Linux/Python 3.12.14: 128 unit tests plus 49 HTTP/network
groups; the five M1 checks are included in M2's 11 groups. Browser layout,
phone/CA/firewall and native Windows 0.4+ operations remain unverified.

Do not commit runtime data, credentials, certificate private keys, virtual
environments, test logs or generated ZIPs. Update current documentation with
source changes. Historical M1–0.5 docs are explicitly marked historical.
