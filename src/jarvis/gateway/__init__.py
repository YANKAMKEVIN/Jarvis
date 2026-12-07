"""Gateway: lets a paired phone drive this Mac's Jarvis over TLS.

The phone never talks to a tool directly. It sends a written request, which
becomes a planner mission (same allowlist, locks, journal and safe mode as the
voice), and it confirms or cancels the outward actions Jarvis prepared.
"""
