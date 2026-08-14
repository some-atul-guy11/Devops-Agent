"""
Shared run context passed to every agent/tool call.

This is what satisfies the "memory / context management" requirement:
instead of each agent re-fetching or re-deriving basic facts about the
deployment under investigation, they read and write to this shared
object as the run progresses.
"""

from dataclasses import dataclass, field


@dataclass
class DevOpsContext:
    deployment_id: str = ""
    service: str = ""
    commit_sha: str = ""
    notes: list[str] = field(default_factory=list)

    def log(self, note: str) -> None:
        self.notes.append(note)
