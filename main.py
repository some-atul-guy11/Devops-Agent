"""
AI DevOps Engineering Manager — demo runner.

Usage:
    python main.py            # runs the FAILURE deployment scenario
    python main.py --success  # runs the SUCCESS deployment scenario

The full agent chain (Deployment Manager -> Log Analysis -> [Root Cause
Analysis] -> Engineering Coordinator, or Deployment Manager -> Release
Notes -> Release Formatter) now runs as a SINGLE Runner.run() call: the
agents hand off to each other autonomously. main.py only steps back in
at the very end for the human-approval gate before anything is "sent."

Requires GEMINI_API_KEY to be set (e.g. in a .env file, loaded below).
"""

import argparse
import asyncio
import logging

from dotenv import load_dotenv
from agents import Runner

from agents_def import deployment_manager_agent
from context import DevOpsContext
from schemas import IncidentReport, ReleaseNotes

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
log = logging.getLogger("devops-agent")


def print_header(title: str) -> None:
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


async def run_pipeline(use_success_example: bool) -> None:
    ctx = DevOpsContext()

    print_header("Running full agent chain (Deployment Manager -> ... -> Formatter)")
    prompt = (
        "A new deployment event needs to be checked. "
        f"use_success_example={use_success_example}"
    )

    try:
        result = await Runner.run(
            deployment_manager_agent,
            prompt,
            context=ctx,
        )
    except Exception as exc:  # noqa: BLE001 — top-level demo error boundary
        log.error("Pipeline failed: %s", exc)
        return

    final_output = result.final_output
    print(f"\nFinal agent in chain: {result.last_agent.name}")
    print(f"Output type: {type(final_output).__name__}")
    print(final_output)

    if isinstance(final_output, IncidentReport):
        await human_approval_gate(
            draft=final_output.slack_message_draft,
            on_approve=lambda: send_to_slack("#eng-alerts", final_output.slack_message_draft),
        )
    elif isinstance(final_output, ReleaseNotes):
        await human_approval_gate(
            draft=final_output.slack_message_draft,
            on_approve=lambda: send_to_slack("#eng-releases", final_output.slack_message_draft),
        )
    else:
        print_header("Pipeline ended without a recognized structured output.")
        print("Check the agent chain instructions/handoffs if this happens unexpectedly.")


async def human_approval_gate(draft: str, on_approve) -> None:
    """A simple CLI human-in-the-loop gate. Nothing is sent to the team
    until a human explicitly approves the drafted message."""
    print_header("HUMAN APPROVAL REQUIRED")
    print("Draft message:\n")
    print(draft)
    print()
    choice = input("Approve and send this message? (y/n): ").strip().lower()
    if choice == "y":
        on_approve()
    else:
        log.info("Message rejected by human reviewer. Nothing was sent.")


def send_to_slack(channel: str, message: str) -> None:
    print_header(f"SENDING TO SLACK ({channel})")
    print(message)
    print("\n[Simulated send — swap this for a real Slack API call in production.]")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI DevOps Engineering Manager demo")
    parser.add_argument(
        "--success",
        action="store_true",
        help="Run the successful-deployment scenario instead of the failure scenario.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(run_pipeline(use_success_example=args.success))
