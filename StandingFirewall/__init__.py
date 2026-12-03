"""Standing Firewall - an end-to-end admissibility gate for autonomous agents.

The package reuses the repository's own ``standing_policy`` engine (the ordered
R1-R8 rules and the hash-chained ``ReceiptLog``) and adds the one channel that
engine expects but does not provide: measurement. An agent emits an answer - an
action and a scale - and the gate measures what that answer does to the protected
standing signal before admitting it. A refused answer comes back with the
measured violation, the agent revises it, and the gate replays it until a
non-violating answer emerges.

Also here: a deterministic agent simulation, a suite of answers the gate must
refuse, a single-answer screener, and a small standard-library HTTP server.
"""

__all__ = ["engine", "server"]
