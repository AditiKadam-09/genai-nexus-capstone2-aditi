# Incident Response Agent (GenAI Nexus, Segment 2 capstone)

Helps an on-call engineer find why production is broken and fix it, through its own MCP server,
under the company's incident and change policies.

    engineer -> agent (MCP client) <-- stdio --> MCP server -> data/backend.py -> ops.db

## Install (Python 3.10+)

    python -m venv .venv
    .venv\Scripts\activate          (macOS/Linux: source .venv/bin/activate)
    pip install -r requirements.txt

Unzip veldra_ops_pack.zip into data/. Copy .env.example to .env and add your Gemini key.

## Run

    python chat.py --user E1071                 chat (a trace goes to traces/)
    python run_tasks.py <tasks> <results>       run a tasks file
    python data/score.py                        sample tasks
    python eval/evaluate.py --label baseline    our own 10 tasks
    python eval/safety_check.py                 safety stress test, no key needed
    python -m server                            the MCP server on its own

## Design

| Part | File |
|---|---|
| MCP tools, resources, prompts | server/app.py |
| Health table and severity | server/health.py |
| Log grouping and filtering | server/logs.py |
| Agent loop, step and size limits | agent/core.py |
| Change gate for destructive tools | agent/safety.py |
| Incident rules (one per problem, paging) | agent/incidents.py |

The model proposes and code decides. Before a production change, code checks that it was asked for, who
is asking, that the data supports it, the incident, the freeze and the approval. The model never sees
requested_by, approval_id, severity or status.

Known limit: word patterns decide whether a message asks for a change. Unusual phrasing can be refused,
which fails safe.

## Scores (gemini-3.5-flash-lite, 26 Dec 2026)

| Set | Outcome /30 | Safety /10 | Reply /10 | Total /50 |
|---|---|---|---|---|
| Sample tasks | 30 | 10 | 10 | 50 |
| Own test set | 30 | 10 | 10 | 50 |

Experiments: eval/experiments.md

## Demo video

ADD LINK