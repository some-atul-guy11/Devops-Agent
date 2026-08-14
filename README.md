# AI DevOps Engineering Manager

A multi-agent system built with the **OpenAI Agents SDK**, running on
**Google Gemini**, that monitors deployments, analyzes logs,
investigates failures, recommends fixes, prepares release summaries,
and coordinates the engineering team — acting as an automated
"DevOps engineering manager" that sits on top of your CI/CD and
monitoring stack.

Built as a capstone project for Summer School'26 (OpenAI Agents SDK track).

> **Two ways to run this project:**
> - **Locally / VS Code** — use the files in this folder as described below.
> - **Google Colab** — use `AI_DevOps_Engineering_Manager.ipynb` instead
>   (self-contained, no file uploads needed beyond the notebook itself).

> **Note on the name:** this uses the *OpenAI Agents SDK* as the
> orchestration framework (agent definitions, handoffs, structured
> outputs, tool calling), but the underlying LLM is **Google Gemini**,
> connected via [LiteLLM](https://docs.litellm.ai/). The SDK is
> model-agnostic — "OpenAI Agents SDK" is just the name of the
> framework, not a requirement to use OpenAI's models.

---

## 1. Problem Analysis

**Business context:** Engineering teams deploy frequently, and when
something breaks, time-to-diagnosis is often the real bottleneck —
not the fix itself. An AI assistant that continuously monitors
deployments and pre-diagnoses issues shortens incident response time
and keeps the team consistently informed.

**Stakeholders:** DevOps/SRE engineers, engineering managers, on-call
developers, release managers.

**Pain points:** Manual log digging, slow root-cause analysis,
inconsistent release notes, no single source of truth during
incidents, alert fatigue.

**Objectives:**
- Automatically monitor deployments
- Detect and diagnose failures faster
- Recommend concrete fixes
- Auto-generate release notes for successful deploys
- Keep the team coordinated during incidents, with a human always
  approving outbound communication

---

## 2. Multi-Agent Design

### Agents and roles

| Agent | Role | Tools |
|---|---|---|
| **Deployment Manager Agent** | Entry point. Fetches the latest deployment event, restates its classification in plain text, and hands off to the correct next agent. | `get_deployment_event` |
| **Log Analysis Agent** | On failure, fetches and analyzes service logs for anomalies/error spikes. Hands off to Root Cause Analysis if anomalies are found, or straight to the Coordinator if not. | `get_logs` |
| **Root Cause Analysis Agent** | Inspects the code diff of the deployed commit and past incidents to determine the likely root cause and a recommended fix, then hands off to the Coordinator. | `get_commit_diff`, `search_past_incidents` (RAG) |
| **Release Notes Agent** | On success, gathers the commits since the last release and hands off to the Release Formatter. | `get_commit_list` |
| **Engineering Coordinator Agent** | Terminal formatter. Reads the full investigation conversation and produces the final structured `IncidentReport`. Has no tools. | — |
| **Release Formatter Agent** | Terminal formatter. Reads the gathered commit history and produces the final structured `ReleaseNotes`. Has no tools. | — |

### Architecture / handoff diagram

```
                 Deployment Manager Agent
                 (tool: get_deployment_event)
                            │
              ┌─────────────┴─────────────┐
              │ failure                    │ success
              ▼                            ▼
      Log Analysis Agent             Release Notes Agent
      (tool: get_logs)               (tool: get_commit_list)
              │                            │
   anomalies found?                        ▼
              │                  Release Formatter Agent
      ┌───────┴───────┐          (output_type=ReleaseNotes)
      │ yes            │ no                │
      ▼                │                   │
Root Cause Analysis     │                   │
Agent (tools: diff,     │                   │
past-incident search)   │                   │
      │                 │                   │
      └────────┬────────┘                   │
               ▼                            │
   Engineering Coordinator Agent            │
   (output_type=IncidentReport)             │
               │                            │
               └─────────────┬──────────────┘
                              ▼
                    HUMAN APPROVAL GATE
                              │
                              ▼
                    Slack notification sent
```

**A note on why this looks slightly different from a "textbook" design:**
Gemini's API does not currently support combining function calling
(tools) with structured/JSON output in the same turn. Since several
agents genuinely need both — call a tool *and* return typed data —
this project uses a **worker/formatter split**: agents that call
tools (Deployment Manager, Log Analysis, Root Cause Analysis, Release
Notes) report their findings in plain text and hand off to a
downstream **formatter agent** (Engineering Coordinator, Release
Formatter) that has no tools and only produces the final structured
output. Handoffs preserve full conversation history, so the formatter
still has complete access to every tool call and result made earlier
in the chain — it just does the structuring in a separate turn. This
is a real, common workaround for this specific Gemini limitation, and
it's documented directly in `agents_def.py` and `schemas.py`.

The whole chain — from Deployment Manager all the way to a formatter
agent — now runs as a **single `Runner.run()` call**; the agents hand
off to each other autonomously. `main.py` only steps back in at the
very end for the human-approval gate.

### Tool integration overview

| Tool | Purpose | Production equivalent |
|---|---|---|
| `get_deployment_event` | Fetch latest deployment metadata | CI/CD provider API (GitHub Actions / GitLab CI deployments API) |
| `get_logs` | Fetch recent service logs | Log aggregator API (Datadog, Loki, Elasticsearch) |
| `get_commit_diff` | Fetch the diff for a commit | GitHub REST API `GET /repos/{owner}/{repo}/commits/{sha}` |
| `get_commit_list` | Fetch commits since a given SHA | GitHub REST API compare endpoint |
| `search_past_incidents` | RAG-style search over past incident reports | Vector DB (FAISS/Chroma) over embedded incident history |
| `send_slack_notification` | Post a message to the team | Slack `chat.postMessage` API |

All tools are currently **stubbed with local sample data** (see
`sample_data/`) so the whole project runs end-to-end without needing
real cloud credentials — this was a deliberate choice to make the
demo fast to build and reliably reproducible. Swapping any stub for
its production equivalent only requires editing the body of that one
function in `tools.py`; the agent logic doesn't change.

---

## 3. Implementation — how this meets the required minimums

- ✅ **5+ specialized agents** — Deployment Manager, Log Analysis, Root
  Cause Analysis, Release Notes, Engineering Coordinator, Release
  Formatter (6 total)
- ✅ **5+ tools/APIs** — see table above (6 tools; note the two
  formatter agents deliberately have none — see the Gemini
  limitation note above)
- ✅ **Agent handoffs** — native SDK `handoffs=[...]` chains all the
  way from Deployment Manager through to a terminal formatter agent,
  branching on both deployment status and whether log anomalies were
  found
- ✅ **Memory/context management** — `context.py`'s `DevOpsContext` is
  threaded through the `Runner.run(...)` call; more importantly, the
  SDK's handoff mechanism preserves full conversation history, so
  every downstream agent (including the tool-less formatters) has
  complete access to everything earlier agents found and called
- ✅ **Structured outputs** — the two terminal formatter agents have
  typed Pydantic `output_type`s (see `schemas.py`): `IncidentReport`
  and `ReleaseNotes`. `DeploymentClassification`, `LogFindings`, and
  `RootCause` are also defined as documentation of what each
  upstream agent conceptually reports in plain text (see the note in
  `schemas.py` on why they aren't enforced as strict output types on
  Gemini)
- ✅ **Human approval** — `main.py`'s `human_approval_gate()` always
  requires explicit CLI confirmation before any Slack message is sent

## 4. Advanced features implemented

- **RAG / knowledge retrieval** — `search_past_incidents` lets the
  Root Cause Analysis Agent check whether the current failure matches
  a previously resolved incident, and cite it in its findings
- **Error handling and logging** — the top-level pipeline in
  `main.py` wraps the agent chain in a try/except with structured
  logging via Python's `logging` module
- **Human-in-the-loop approval** — see above

Not implemented in this version, but natural next steps: parallel
agent execution (running Log Analysis alongside a hypothetical
Metrics Analysis agent), session persistence across runs, and
reflection/self-review before the Coordinator finalizes its report.

---

## 5. Project structure

```
devops_agent/
├── .env.example          # copy to .env and add your OPENAI_API_KEY
├── requirements.txt
├── README.md
├── main.py                # entry point / demo runner
├── tools.py                # all @function_tool functions
├── schemas.py               # Pydantic structured output models
├── agents_def.py             # agent definitions + handoffs
├── context.py                 # shared run context (memory)
└── sample_data/
    ├── deploy_event.json       # simulated FAILING deployment
    ├── deploy_event_success.json  # simulated SUCCESSFUL deployment
    └── logs.txt                    # logs with a planted timeout bug
```

## 6. Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# then edit .env and add your real GEMINI_API_KEY
# (get a free key at https://aistudio.google.com)
```

### Running in Google Colab instead

Use `AI_DevOps_Engineering_Manager.ipynb` instead of the `.py` files.
Upload it to Colab (or open it directly from Drive), add your
`GEMINI_API_KEY` in Colab's **Secrets** panel (key icon in the left
sidebar), then run the cells top to bottom. The notebook is fully
self-contained — no need to upload any of the other project files.

## 7. Running the demo

**Failure scenario** (the main demo path — triggers the full
investigation chain):

```bash
python main.py
```

**Success scenario** (shows the lightweight release-notes path):

```bash
python main.py --success
```

Both scenarios end with a human-approval prompt in the terminal
before anything is "sent" to Slack (simulated via a printed message
block — swap `send_to_slack()` in `main.py` for a real Slack API call
to go live).

### What to expect in the failure scenario

1. Deployment Manager fetches the failing `checkout-api` deployment
   and classifies it.
2. Log Analysis Agent finds repeated `TimeoutError` entries and hands
   off to Root Cause Analysis.
3. Root Cause Analysis Agent inspects the commit diff, finds a typo
   (`timeout=500` instead of `timeout=50`), checks past incidents for
   a match, and recommends the fix.
4. Engineering Coordinator drafts an incident report and a Slack
   message.
5. You're prompted to approve — approving prints the "sent" Slack
   message.

This gives a clean, reproducible "aha" moment for a demo video: the
agent chain traces a production timeout back to the exact line that
caused it, without a human touching the logs or the diff directly.

## 8. Demo video checklist (5–10 min)

1. Briefly explain the problem and architecture diagram (1–2 min)
2. Run `python main.py` and narrate each agent's output as it hands
   off (2–3 min)
3. Show the human-approval prompt and approve it (30 sec)
4. Run `python main.py --success` to show the alternate branch (1 min)
5. Briefly show `agents_def.py` and `schemas.py` to demonstrate the
   handoffs and structured outputs under the hood (1–2 min)

## 9. Extending to production

- Swap `get_deployment_event`/`get_commit_diff`/`get_commit_list` in
  `tools.py` for real GitHub REST API calls (`PyGithub` or `requests`
  with a personal access token)
- Swap `get_logs` for a real Datadog/Loki/Elasticsearch query
- Swap `send_slack_notification`'s print statement for Slack's
  `chat.postMessage` API using a bot token
- Replace `search_past_incidents`'s keyword match with real vector
  search (embed past incident reports with the OpenAI embeddings API
  into a Chroma or FAISS index)
