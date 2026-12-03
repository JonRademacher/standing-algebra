"""Standing Firewall - an end-to-end admissibility console for autonomous agents.

The package reuses the repository's own ``standing_policy`` engine (the ordered
R1-R8 rules and the hash-chained ``ReceiptLog``) and adds a deterministic agent
simulation, an adversarial test suite, and a small standard-library HTTP server.
"""

__all__ = ["engine", "server"]
