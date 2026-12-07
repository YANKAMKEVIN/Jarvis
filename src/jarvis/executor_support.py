"""Result type, capability table and routing debug output of the text executor."""

import os
from dataclasses import dataclass, field

from jarvis.knowledge.models import SourceReference
from jarvis.routing import RequestType

# Actions run through a capability (security check, real state read back)
# rather than a raw MacOSTools call: (capability, method, argument kind).
CAPABILITY_ACTIONS = {
    "lock_screen": ("system", "lock_screen", None),
    "set_brightness": ("system", "set_brightness", "level"),
    "play_pause": ("media", "play_pause", None),
    "next_track": ("media", "next_track", None),
    "previous_track": ("media", "previous_track", None),
    "minimize_window": ("windows", "minimize_window", "app"),
}


@dataclass
class ExecutionResult:
    message: str
    needs_confirmation: bool = False
    intent: object | None = None
    request_type: RequestType | None = None
    requires_external_knowledge: bool = False
    external_knowledge_retrieved: bool = False
    sources: list[SourceReference] = field(default_factory=list)


def debug_routing(event: str, **fields) -> None:
    if os.environ.get("JARVIS_DEBUG_ROUTING") != "1":
        return

    print("============== JARVIS ROUTING DEBUG ==============")
    print(f"EVENT: {event}")

    for key, value in fields.items():
        print(f"{key}: {value}")

    print("==================================================")
