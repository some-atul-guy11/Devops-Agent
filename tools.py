"""
Tools available to the DevOps agents.

For this capstone demo, the CI/CD and log sources are simulated with
local JSON/text files so the project runs end-to-end without needing
real cloud credentials. Each stub below shows exactly where you'd
swap in a real API call (GitHub REST API, Datadog/Loki, Slack) for a
production version — that's called out in the README as well.
"""

import json
import os

from agents import function_tool

DATA_DIR = os.path.join(os.path.dirname(__file__), "sample_data")


@function_tool
def get_deployment_event(use_success_example: bool = False) -> str:
    """Fetch the latest deployment event.

    In production this would call your CI/CD provider's API, e.g.
    GET https://api.github.com/repos/{owner}/{repo}/deployments

    Args:
        use_success_example: If True, returns a successful deployment
            event instead of the default failing one. Useful for
            demoing the success branch of the workflow.
    """
    filename = "deploy_event_success.json" if use_success_example else "deploy_event.json"
    with open(os.path.join(DATA_DIR, filename)) as f:
        return f.read()


@function_tool
def get_logs(service: str) -> str:
    """Fetch recent application logs for a given service.

    In production this would call a log aggregator API, e.g.
    Datadog Logs API or a Loki/Elasticsearch query.

    Args:
        service: The name of the service to fetch logs for.
    """
    path = os.path.join(DATA_DIR, "logs.txt")
    if not os.path.exists(path):
        return f"No logs found for service '{service}'."
    with open(path) as f:
        return f.read()


@function_tool
def get_commit_diff(commit_sha: str) -> str:
    """Fetch the code diff introduced by a given commit.

    In production this would call:
    GET https://api.github.com/repos/{owner}/{repo}/commits/{commit_sha}

    Args:
        commit_sha: The short SHA of the commit to inspect.
    """
    # Simulated diff containing a deliberate bug (typo: 500 instead of 50)
    # so the agent chain has something concrete to trace back to.
    return (
        "diff --git a/app/payments_client.py b/app/payments_client.py\n"
        "index 3f2a1c9..7b1e0aa 100644\n"
        "--- a/app/payments_client.py\n"
        "+++ b/app/payments_client.py\n"
        "@@ -12,7 +12,7 @@ class PaymentsClient:\n"
        "     def __init__(self, base_url: str):\n"
        "         self.base_url = base_url\n"
        "-        self.timeout = 50  # seconds\n"
        "+        self.timeout = 500  # seconds (typo introduced in this commit)\n"
        "\n"
        "     def charge(self, session_id: str):\n"
        "         return requests.post(f'{self.base_url}/charge', timeout=self.timeout)\n"
    )


@function_tool
def get_commit_list(since_sha: str) -> str:
    """Fetch a list of commit messages merged since a given commit SHA,
    used to build release notes.

    In production this would call:
    GET https://api.github.com/repos/{owner}/{repo}/compare/{since_sha}...HEAD

    Args:
        since_sha: The commit SHA to diff against.
    """
    return (
        "fix: retry logic for flaky network calls\n"
        "feat: add response caching layer for product listings\n"
        "chore: bump dependency versions\n"
        "docs: update API README with new auth flow"
    )


@function_tool
def search_past_incidents(query: str) -> str:
    """Search a knowledge base of past incident reports for similar issues.

    This is a lightweight RAG-style tool: in production you'd embed
    past incident reports into a vector store (e.g. FAISS/Chroma) and
    do a similarity search. Here it does a simple keyword match over
    a small local knowledge base to keep the demo self-contained.

    Args:
        query: A short description of the current issue to search for.
    """
    knowledge_base = [
        {
            "id": "INC-2026-014",
            "summary": "checkout-api outage caused by payments-gateway timeout misconfiguration",
            "resolution": "Reverted timeout value from 500s to 50s; added config validation in CI.",
        },
        {
            "id": "INC-2026-009",
            "summary": "product-catalog service degraded due to missing cache TTL",
            "resolution": "Added explicit TTL to cache layer config.",
        },
    ]
    query_lower = query.lower()
    matches = [
        inc for inc in knowledge_base
        if any(word in inc["summary"].lower() for word in query_lower.split())
    ]
    if not matches:
        return "No similar past incidents found."
    return json.dumps(matches, indent=2)


@function_tool
def send_slack_notification(channel: str, message: str) -> str:
    """Send a message to a Slack channel.

    In production this would call Slack's chat.postMessage API with a
    bot token. Here it just prints the message so the demo is fully
    runnable without external credentials.

    Args:
        channel: The Slack channel to post to, e.g. '#eng-alerts'.
        message: The message content to send.
    """
    print(f"\n{'=' * 60}")
    print(f"[SLACK NOTIFICATION -> {channel}]")
    print(message)
    print(f"{'=' * 60}\n")
    return f"Message sent to {channel}."
