"""
Structured output schemas for the AI DevOps Engineering Manager.

Every agent in this project returns typed data instead of free-form
text where possible. This satisfies the "structured outputs"
requirement and makes agent-to-agent handoffs reliable.

Note on DeploymentClassification and LogFindings below: these were
originally wired as strict output_type schemas on the Deployment
Manager and Log Analysis agents. However, Gemini's API does not
support combining function calling (tools) with structured/JSON
output in the same turn, and those two agents both need tools. They
now report their findings in plain text instead (see agents_def.py
for the full explanation) and hand off to a downstream "formatter"
agent. These two schemas are kept here as documentation of what each
agent conceptually reports, and can be re-enabled as real output_type
values if you swap to a model provider without this limitation (e.g.
plain OpenAI models).
"""

from pydantic import BaseModel, Field
from typing import Literal


class DeploymentClassification(BaseModel):
    """Conceptual output of the Deployment Manager Agent (see note above)."""
    deployment_id: str
    service: str
    commit_sha: str
    status: Literal["success", "failure"]
    risk_level: Literal["low", "medium", "high"] = Field(
        description="Rough risk assessment based on the deployment metadata."
    )
    reasoning: str = Field(description="Short explanation of the classification.")


class LogFindings(BaseModel):
    """Conceptual output of the Log Analysis Agent (see note above)."""
    service: str
    anomalies_found: bool
    error_count: int
    error_summary: str = Field(description="Plain-language summary of what the logs show.")
    suspicious_lines: list[str] = Field(
        default_factory=list,
        description="The specific log lines that indicate the problem.",
    )


class RootCause(BaseModel):
    """Conceptual output of the Root Cause Analysis Agent (see note above —
    it reports findings in plain text and hands off to the Engineering
    Coordinator Agent, which produces the actual structured IncidentReport)."""
    likely_cause: str
    affected_file: str
    affected_line: str = ""
    confidence: Literal["low", "medium", "high"]
    recommended_fix: str


class IncidentReport(BaseModel):
    """Output of the Engineering Coordinator Agent for a failed deployment."""
    deployment_id: str
    severity: Literal["low", "medium", "high", "critical"]
    summary: str
    root_cause: str
    recommended_fix: str
    affected_service: str
    slack_message_draft: str = Field(
        description="The exact message that would be posted to the team, pending human approval."
    )


class ReleaseNotes(BaseModel):
    """Output of the Release Notes Agent for a successful deployment."""
    deployment_id: str
    service: str
    version: str
    summary: str
    changes: list[str]
    slack_message_draft: str = Field(
        description="The exact message that would be posted to the team, pending human approval."
    )
