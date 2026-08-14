"""
Agent definitions for the AI DevOps Engineering Manager.

Architecture (see README.md for the diagram):

    Deployment Manager Agent  (tool: get_deployment_event)
                |
      +---------+---------+
      | failure            | success
      v                    v
    Log Analysis Agent    Release Notes Agent  (tool: get_commit_list)
    (tool: get_logs)             |
      |                          v
      | anomalies found?  Release Formatter Agent
      |                    (output_type=ReleaseNotes)
      +--- yes ---> Root Cause Analysis Agent
      |             (tools: get_commit_diff, search_past_incidents)
      |                          |
      +--- no ------------------>+
      |                          v
      |             Engineering Coordinator Agent
      +------------> (output_type=IncidentReport)

IMPORTANT — a Gemini API constraint that shapes this design:
Gemini's function calling and its structured/JSON output mode cannot be
used in the *same* agent turn ("Function calling with a response mime
type: 'application/json' is unsupported"). Every agent that needs to
call a tool therefore returns plain text (no output_type). Only the two
terminal "formatter" agents (Engineering Coordinator, Release Formatter)
have output_type set, and neither of them has any tools — they just
read the full conversation (which already contains every prior tool
call and result, since handoffs preserve history) and structure it.

This also means the whole pipeline now runs as ONE Runner.run() call:
the LLM chains handoffs autonomously from Deployment Manager all the
way to a formatter agent, and main.py only steps back in for the
human-approval gate at the very end.
"""

import os

from agents import Agent
from agents.extensions.models.litellm_model import LitellmModel

from schemas import IncidentReport, ReleaseNotes
from tools import (
    get_deployment_event,
    get_logs,
    get_commit_diff,
    get_commit_list,
    search_past_incidents,
)


# --- Model configuration -----------------------------------------------
#
# This project uses Google Gemini (via LiteLLM) by default. LiteLLM lets
# the Agents SDK talk to almost any model provider, not just OpenAI, by
# prefixing the model name with the provider (e.g. "gemini/...").
#
# To switch back to a plain OpenAI model instead, set model=None on each
# Agent below (or pass model="gpt-4.1" etc. as a plain string) and make
# sure OPENAI_API_KEY is set instead of GEMINI_API_KEY. Note: OpenAI
# models do NOT have the tools+structured-output limitation described
# above, so on OpenAI you could safely merge each worker back into its
# formatter if you prefer a simpler chain.

GEMINI_MODEL_NAME = os.environ.get("GEMINI_MODEL", "gemini/gemini-2.5-flash")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise RuntimeError(
        "GEMINI_API_KEY is not set. Copy .env.example to .env and add your "
        "Gemini API key (get one free at https://aistudio.google.com)."
    )

model = LitellmModel(model=GEMINI_MODEL_NAME, api_key=GEMINI_API_KEY)


# --- Terminal formatter agents (no tools, structured output only) ----------

engineering_coordinator_agent = Agent(
    name="Engineering Coordinator Agent",
    handoff_description="Produces the final structured incident report from the investigation so far.",
    instructions=(
        "You are the Engineering Coordinator. Read the full conversation so "
        "far — it contains a deployment event, log analysis, and (if "
        "anomalies were found) a root-cause investigation with a code diff.\n"
        "Produce a final IncidentReport:\n"
        "- If a root cause was found, reflect its severity/confidence "
        "accurately (e.g. a clear, high-confidence root cause with a known "
        "fix is usually 'high' severity; anything affecting production "
        "checkout/payment flows should not be rated 'low').\n"
        "- If NO anomalies were found in the logs, this is a low-severity/"
        "informational report noting the deployment failed but no clear "
        "cause was found in the logs, and recommend manual investigation.\n"
        "Always include a concise slack_message_draft suitable for posting "
        "to #eng-alerts. Do not fabricate details that weren't discussed "
        "earlier in the conversation."
    ),
    tools=[],
    output_type=IncidentReport,
    model=model,
)

release_formatter_agent = Agent(
    name="Release Formatter Agent",
    handoff_description="Formats gathered commit history into final structured release notes.",
    instructions=(
        "Read the full conversation so far — it contains the list of "
        "commits merged since the last release. Produce final ReleaseNotes: "
        "a version label, a short summary, and a changes list grouped "
        "sensibly (features, fixes, chores). Include a concise "
        "slack_message_draft suitable for posting to #eng-releases. Do not "
        "fabricate commits that weren't in the conversation."
    ),
    tools=[],
    output_type=ReleaseNotes,
    model=model,
)


# --- Investigation agents (have tools, plain-text output, hand off to a
#     formatter above once their work is done) ------------------------------

root_cause_agent = Agent(
    name="Root Cause Analysis Agent",
    handoff_description="Investigates code changes to find the root cause of a deployment failure.",
    instructions=(
        "You are a senior engineer investigating a production incident. You "
        "will be given a summary of log anomalies for a failing service.\n"
        "1. Call get_commit_diff with the commit SHA to inspect the code "
        "change that was deployed.\n"
        "2. Call search_past_incidents with a short description of the "
        "symptom to check if this matches a known past incident.\n"
        "3. Clearly state, in plain text: the most likely root cause, the "
        "affected file/line, your confidence level, and a concrete "
        "recommended fix.\n"
        "4. Once you have stated your findings, you MUST hand off to the "
        "Engineering Coordinator Agent so it can produce the final report. "
        "Do not try to produce a final structured report yourself."
    ),
    tools=[get_commit_diff, search_past_incidents],
    handoffs=[engineering_coordinator_agent],
    model=model,
)

log_analysis_agent = Agent(
    name="Log Analysis Agent",
    handoff_description="Analyzes service logs for anomalies after a deployment failure.",
    instructions=(
        "You are analyzing logs for a service after a deployment was marked "
        "as a failure.\n"
        "1. Call get_logs for the service to retrieve recent log output.\n"
        "2. Identify error patterns, anomalies, or spikes and clearly state "
        "them in plain text (error count, error types, whether anomalies "
        "were found).\n"
        "3. If you find anomalies, you MUST hand off to the Root Cause "
        "Analysis Agent so it can trace the anomaly back to the code change "
        "that caused it. Clearly restate the service name and your findings "
        "in your handoff message.\n"
        "4. If you find NO anomalies, hand off directly to the Engineering "
        "Coordinator Agent instead, noting clearly that no anomalies were "
        "found.\n"
        "Do not try to produce a final structured report yourself."
    ),
    tools=[get_logs],
    handoffs=[root_cause_agent, engineering_coordinator_agent],
    model=model,
)

release_notes_agent = Agent(
    name="Release Notes Agent",
    handoff_description="Gathers commit history for a successful deployment.",
    instructions=(
        "You are preparing release notes for a successful deployment.\n"
        "1. Call get_commit_list to see what changed since the last "
        "release.\n"
        "2. Clearly restate the commits in plain text.\n"
        "3. You MUST then hand off to the Release Formatter Agent so it can "
        "produce the final structured release notes. Do not try to produce "
        "a final structured report yourself."
    ),
    tools=[get_commit_list],
    handoffs=[release_formatter_agent],
    model=model,
)


# --- Entry point agent ----------------------------------------------------

deployment_manager_agent = Agent(
    name="Deployment Manager Agent",
    handoff_description="Classifies deployment events and routes them to the right follow-up agent.",
    instructions=(
        "You are the entry point for a DevOps automation pipeline.\n"
        "1. Call get_deployment_event to fetch the latest deployment "
        "event.\n"
        "2. Clearly restate, in plain text, the deployment_id, service, "
        "commit_sha, status, and a risk_level assessment based on the "
        "metadata.\n"
        "3. If status is 'failure', hand off to the Log Analysis Agent so "
        "it can investigate. Restate the service name in your handoff "
        "message.\n"
        "4. If status is 'success', hand off to the Release Notes Agent so "
        "it can prepare release notes. Restate the commit_sha as the "
        "baseline to diff against.\n"
        "Always call get_deployment_event first before deciding anything. "
        "Do not try to produce a final structured report yourself."
    ),
    tools=[get_deployment_event],
    handoffs=[log_analysis_agent, release_notes_agent],
    model=model,
)
