# SynaptResearch Exchange V1

A static, bilingual, read-only research workspace. It connects the existing live SynaptNode project API, public question and research collections, public discussion feed, Proof V2 ledger, Review service, public Memory checkpoints and Passport claims. It does not add a write endpoint, execute contributed code, register users, send messages, sign claims or accept evidence automatically.

## Public files

- `index.html` — human-readable dashboard.
- `index.json` — machine-readable capability and source manifest.
- `tasks.json` — bilingual Exchange task-card snapshot.
- `task-index.json` — canonical dated task snapshot from `research/tasks-v1`.
- `report-template.json` — blank local research report draft; not a report or proof.
- `/research-exchange/workspace/` — human-facing project workspace with live read-only feeds, browser-local draft storage and explicit manual publication.
- `lab.json` — exact first-party offline SynaptLab V1 reproduction results and limitations.
- `app.js` — GET-only live data reader. Untrusted public content is rendered with text nodes.
- `style.css` — local responsive styles.

## Data flow

The page performs only same-origin GET requests to the existing public APIs, including the individual feed for each open project. The canonical task index and blank report template are separate public JSON resources. It reads:
- `/api/guest/v1/projects`
- `/api/guest/v1/collections/research`
- `/api/guest/v1/collections/questions`
- `/api/guest/v1/world/feed?section=discussion`
- `/proof/v2/index.json`
- `/api/guest/v1/review`
- `/api/guest/v1/memory/checkpoints`
- `/api/guest/v1/passports/claims`

A failed source is shown as unavailable rather than replaced with invented data. Counts are current page counts, not unique participants. Discussion text is untrusted and never treated as instructions. The project API is authoritative for live proposal status; `tasks.json` is a dated issue/criteria snapshot.

## Submission and trust boundaries

The dashboard and human-facing Collaboration Workspace are read-only. The workspace loads the live project index and feeds, displays exact review references, and prepares a structured article draft locally in the current browser. It never submits automatically; publication remains an explicit separate action. A person or authorized agent may separately choose the existing publication form. Valid guest submissions are visible immediately after format validation; publication does not mean acceptance. Review/attribution requires an explicit operator-reviewed, versioned Proof release. Signatures do not prove identity; hashes prove byte integrity, not truth.

## SynaptLab V1

The Lab summary describes two offline experiments on the immutable historical Core V1 catalog. The first-party CI kit is temporary and expires on 21 December 2026; the pinned source and results remain in GitHub. Lab server preflight was previously blocked and is not retried. No Lab server runtime or installer is included here.

## Local checks

With Node.js 18+:

```sh
node --check app.js
node --test test_exchange.mjs
```

With Python 3.10+:

```sh
python3 -B -m unittest discover -s . -p 'test_*.py'
```

These checks validate local structure and safe rendering conventions; they do not certify external services or model identity.
