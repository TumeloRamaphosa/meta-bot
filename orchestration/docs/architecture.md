# Architecture and build roadmap

## Boundaries

| Owner | Responsibility |
|---|---|
| Ryoku / Herdr | Existing agent roster, remote sessions, worktrees, operator interface |
| Paperclip / Linear | Business projects and authoritative work tickets |
| Meta-Bot | Execution goals, role-scoped tasks, leases, results, review records |
| Hermes / OpenClaw / ORCA | Actual worker execution, tool permissions, isolation |
| Model Bridge in new-one | Existing model providers and inference routing |
| Obsidian / Notion | Approved organizational memory and knowledge |

Reuse the existing systems; Meta-Bot is not a second agent launcher, model gateway or business backlog. A business ticket can be represented by a local execution goal ID; do not mirror whole private ticket bodies into a public repo. Source: existing Ryoku and new-one README and MCP interface inspected during design.

## Data flow

Operator enrolls an existing worker, assigns its role and prepares a goal/task.
Worker requests a lease via HTTP. The role must match, the predecessor must be
approved, and the claim is atomic. A worker renews its lease during execution,
then submits a draft and evidence reference. A local operator examines actual
evidence and either approves or rejects. Expired leases are fenced, recovered
on claim/status, and blocked after three attempts. A blocked task needs an
explicit retry. SQLite persists state across process restart.

Distinct IDs can represent the seven seats: lead, advisor, builder, qa,
designer, reviewer-1 and reviewer-2 (both role reviewer). For independent
review create separately assigned review workflows in the authoritative
task system; v0.1 does not enforce distinct reviewers or two-person approval.

## API contract

- GET /health — no sensitive data.
- POST /v1/claim — bearer agent credential; JSON { "lease_seconds": 300 }.
- POST /v1/task — bearer credential; JSON keys id, lease, action
  (renew, submit, fail); renew accepts lease_seconds, submit/fail require
  nonempty result and evidence.
- 400 invalid request; 403 denied; 409 state conflict; 503 database error.
- No remote enrollment, administrative status, or approval endpoints.
- Credentials are issued via local operator CLI only; revoke then enroll a new
  identity to rotate. A lost worker claim response is recovered after expiry.
- Identical result submissions are idempotent while awaiting review or blocked.
  Lease expiration protects the broker, not side effects already executed.

## Milestones

| ID | Acceptance | v0.1 |
|---|---|---|
| META-001 | Runnable broker, docs and test suite | Implemented |
| META-002 | Registry and authenticated worker protocol | Implemented; live enrollment pending |
| META-003 | Durable goals, dependencies, lease recovery | Implemented; external side effects excluded |
| META-004 | Evidence and reviewed-memory promotion | Evidence ledger implemented; live Obsidian/Honcho adapter pending |
| META-005 | Paperclip/Linear/Ryoku mapping | Interface design; live adapter pending |
| META-006 | Existing phone dashboard reads status from authorized interface | Pending |
| META-007 | Model Bridge routing and hard spending ceilings | Pending; broker itself makes no paid calls |
| META-008 | Recovery and permission regression tests | Local tests; live fleet acceptance pending |

## Deployment and risk

Use a dedicated OS account with a private state directory and encrypted backups.
Never store actual secrets, network discovery outputs, customer data or private
agent logs in Git. Keep the database on one host; SQLite is not a distributed
database. No direct public Internet exposure. For remote agents use approved
private network/TLS, ACLs and rate limits. The broker has no external-action
executor. Approvals and evidence references do not verify artifact authenticity
automatically. Agent ID/lease checks constrain broker writes, not a worker's
own tools. Apply sandbox, spending and external-action controls independently.
Before production: independent security review, load tests, retention policy,
backup/restore drill, tenant isolation and real integration tests.
