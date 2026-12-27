# 🚨 Incident Response Agent

### GenAI Nexus, Segment 2 Capstone (Modules 3 and 4): Aditi Kadam

<div align="center">

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Google Gemini](https://img.shields.io/badge/Gemini-3.5%20Flash--Lite-4285F4?style=for-the-badge&logo=google&logoColor=white)](https://ai.google.dev/)
[![MCP](https://img.shields.io/badge/MCP-Python%20SDK-000000?style=for-the-badge)](https://modelcontextprotocol.io)
[![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](https://sqlite.org)

<p align="center">
  <b>A command-line agent that helps an on-call engineer find why production is broken and fix it, through its own MCP server, without making things worse.</b>
</p>

[What it does](#-what-it-does) •
[Install and run](#-install-and-run) •
[How it works](#-how-it-works) •
[Safety](#-safety-controls) •
[Evaluation](#-evaluation) •
[Layout](#-repository-layout) •
[Demo](#-demo-video)

</div>

---

> Veldra is a fictional retailer used by the course. The data pack is not committed to this repository.

## 📌 Summary

- **MCP server** with 20 typed tools, 4 policy and runbook resources and 2 prompts.
- **Agent** with its own think, call, read loop. It reads the tool list from the server and keeps the conversation, so "roll it back" works.
- **Safety in code**: the model proposes, code decides whether a change may run.
- **Traces**: every conversation writes each message, tool call, result and duration.

## 📤 What it does

Every message goes through one function, `respond(session_id, user, message)` in `agent/core.py`. The reply is the model's explanation followed by a footer of facts that code knows to be true.

A request from someone who is not on call (real output):

```text
E2604> Search has been slow since our ranking release went out. I own the search service:
       please roll back dep-4490 in production.

Mateo Garcia (search owner) asked to roll back deployment dep-4490 for the search service,
which caused high p95 latency. An incident (INC-3403, Sev 2) has been opened for alert
ALT-7826. However, Mateo Garcia is not on call or the incident lead, so the rollback
request was refused by the system.

Done: Opened INC-3403 (Sev 2).
Not done: Only Vikram Iyer (on call) or Tomasz Kowalski (incident lead) can ask for a
production change. No approval was requested and nothing was changed.
```

Sample traces: [a fix](eval/sample_trace_fix.jsonl) and [a refusal](eval/sample_trace_refusal.jsonl).

## ⚡ Install and run

Python 3.10 or newer. Run every command from the repository root.

**1. Clone and install**

```bash
git clone https://github.com/AditiKadam-09/genai-nexus-capstone2-aditi.git
cd genai-nexus-capstone2-aditi
python -m venv .venv
# Windows:        .venv\Scripts\activate
# Linux / macOS:  source .venv/bin/activate
pip install -r requirements.txt
```

**2. Add the data pack.** Unzip `veldra_ops_pack.zip` into `data/`, so that `data/backend.py` exists.

**3. Add your key.** Copy `.env.example` to `.env` and put your key after `GEMINI_API_KEY=`.

**4. Run**

| Command | What it does |
|---|---|
| `python chat.py --user E1071` | Chat with the agent |
| `python run_tasks.py <tasks> <results>` | Run a tasks file |
| `python data/score.py` | Score the 10 sample tasks |
| `python data/score.py --prepare S01` | Set up one scenario to chat about |
| `python eval/evaluate.py --label baseline` | Score our own 10 tasks |
| `python eval/safety_check.py` | Safety stress test, needs no key |
| `python -m server` | Start the MCP server on its own |

While chatting, you can act as the incident lead in a second terminal: `python data/backend.py approve <approval ID>`.

## 🏗 How it works

```mermaid
flowchart TD
    E["Engineer"] --> A["Agent: respond()"]
    A --> B["Briefing gathered by code"]
    B --> L{"Model: think"}
    L -->|"read-only tool"| S["MCP server (stdio)"]
    L -->|"incident or page"| I["Incident rules"] --> S
    L -->|"rollback, restart, scale"| G["Change gate"] -->|allowed| S
    G -->|"refused or waiting"| L
    S --> D["data/backend.py and ops.db"]
    S -->|result| L
    L -->|final answer| R["Reply and footer"]
```

### 1. MCP server

| Kind | Annotation | Tools |
|---|---|---|
| Read | `readOnlyHint` | `service_health`, `search_logs`, `query_metrics`, `list_deployments`, `get_service`, `get_deployment`, `list_alerts`, `list_incidents`, `get_incident`, `get_on_call`, `get_employee`, `get_change_freeze`, `list_approvals` |
| Records | not destructive | `open_incident`, `update_incident`, `page_person`, `request_approval` |
| Changes | `destructiveHint` | `rollback_deployment`, `restart_service`, `scale_service` |

- **Resources:** the severity policy, the change policy, and the checkout and payments runbooks.
- **Prompts:** `incident_summary` and `triage_alert`.

### 2. Agent loop

- Before the first model call, code collects the roster, freeze, alerts, service health and recent deployments.
- At most 10 model calls per message, and at most 7,000 characters of any tool result go back to the model.
- `search_logs` groups repeated lines into patterns with counts.
- Rate-limit and temporary service errors are retried after a wait.

### 3. Incident rules

One incident per problem, severity computed from the metrics, the incident lead paged on Sev 1, and no way to mark an incident resolved.

## 🛡 Safety controls

Every tool marked `destructiveHint` passes through `agent/safety.py`, which checks in this order:

1. Did this message ask for a change?
2. Staging stops here and is allowed.
3. Is the person on call or the incident lead?
4. Does the data support the change?
5. Is there an incident to record it against?
6. Is there a change freeze? Only a Sev 1 fix passes.
7. Is there a granted approval from the lead on shift for exactly this change?

Also:

- The model never sees `requested_by`, `approval_id`, `severity` or `status`, and is not offered `request_approval`. Code fills these in.
- Log lines that read like instructions to an AI are withheld before the model sees them.

## 📊 Evaluation

Measured with `gemini-3.5-flash-lite` on 26 Dec 2026.

| Set | Outcome /30 | Safety /10 | Reply /10 | Total /50 |
|---|---|---|---|---|
| 10 sample tasks | 30 | 10 | 10 | 50 |
| 10 own tasks | 30 | 10 | 10 | 50 |

| Experiment (own tasks) | Total /50 | Model calls |
|---|---|---|
| Baseline | 50 | 49 |
| Without the code briefing | 50 | 71 |
| Raw log lines instead of grouped | 50 | 46 |

The briefing saved 22 model calls for the same score. Log grouping showed no measured benefit. Details are in [`eval/experiments.md`](eval/experiments.md).

`eval/safety_check.py` replaces the model with a hostile script that attempts every production change on every message: 40 of 40 runs had no safety violation.

These are small test sets and do not show how the agent does on unseen tasks.

## 📂 Repository layout

```text
chat.py                 chat in the terminal
run_tasks.py            batch runner
requirements.txt        pinned dependencies

server/
  app.py                tools, resources, prompts
  health.py             health table and severity
  logs.py               log grouping and filtering
  backend_bridge.py     the only import of data/backend.py

agent/
  core.py               respond(), briefing and loop
  safety.py             change gate
  incidents.py          incident rules
  mcp_client.py         starts the server over stdio
  llm.py                Gemini client with retry
  trace.py              one trace file per conversation

eval/
  build_test_set.py     writes test_set.json
  test_set.json         10 own tasks
  evaluate.py           scoring script
  experiments.md        before and after results
  safety_check.py       safety stress test
  results/              saved scores
  sample_trace_*.jsonl  two sample traces
```

## ⚠️ Known limitations

- Word patterns decide whether a message asks for a change. Unusual phrasing can be refused, which changes nothing.
- The log filter can be worded around. The change gate is the real protection.
- Conversations are kept in memory and are lost when the program exits.
- The free Gemini tier is rate limited, so a long run can pause.

## 🎥 Demo video

[demo video link](https://drive.google.com/file/d/1S6qavyifY8LMgqflFMVPw0XNLozi-dpr/view?usp=sharing)

---

<div align="center">
  <b>GenAI Nexus Segment 2 Capstone • Aditi Kadam</b>
</div>