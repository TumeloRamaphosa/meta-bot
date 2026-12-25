# Meta-Bot | Studex Agentic OS

A **local-first, durable coordination broker** for existing AI workers. Meta-Bot does not replace Hermes, OpenClaw, ORCA, Ryoku, Paperclip, or the Studex Model Bridge. It gives enrolled workers an opt-in protocol for claiming bounded assignments and returning evidence for human review.

## v0.1 scope

- Durable SQLite goals, dependent tasks, agent registry and append-only application event history.
- Atomic role-based task claiming, renewable leases, stale-worker fencing, retries and blocked states.
- Per-worker bearer credentials (stored as hashes), revocation, loopback-only HTTP API.
- Submission requires a result and evidence reference; only a local operator may approve completion.
- Existing agents use a small Python client; no arbitrary shell execution or model calls inside the broker.

No third-party dependencies. Python 3.11+. No live fleet, external accounts or paid models are configured by default. This is a single trusted operator / single-workspace pilot; not a multi-tenant production service.

## Quick start

```bash
python3 meta.py init
python3 meta.py goal demo "Pilot a recoverable agent task"
python3 meta.py enroll builder-1 builder
python3 meta.py task task-1 demo builder "Draft a feature plan" --acceptance "Plan and test criteria attached"
python3 meta.py serve
```

Copy the one-time enrollment token securely into the worker environment. In another terminal:

```bash
# use your secret manager or read the value without terminal echo
read -rs METABOT_AGENT_TOKEN; export METABOT_AGENT_TOKEN
python3 worker.py claim
# Save the returned task ID and lease safely; perform the draft in your existing agent harness.
python3 worker.py submit task-1 --lease "<lease-from-claim>" --result "Draft ready" --evidence "path/to/reviewed-draft.md"
unset METABOT_AGENT_TOKEN
```

The local operator reviews the actual artifact and acceptance criteria, then runs:

```bash
python3 meta.py status
python3 meta.py approve task-1 --note "Inspected draft and criteria"
python3 -m unittest discover -s tests -v
```

The database defaults to a private directory under your home folder. Override it consistently using `METABOT_DB`. Use `meta.py revoke AGENT_ID` to disable a worker, `meta.py retry TASK_ID --note ...` to reopen a blocked task, and `--after TASK_ID` to enforce a reviewed prerequisite. See `docs/architecture.md` and `docs/agent-onboarding.md`.

**Safety:** Task approval records acceptance; it is not permission to merge, deploy, purchase, send mail or perform other external operations. External tool permissions must be enforced by the runtime. Do not paste credentials or lease tokens into shared chat, logs or public Git. Use a private TLS-authenticated proxy if agents run on separate machines; the service binds only to localhost. Treat task briefs, evidence and results as confidential.
