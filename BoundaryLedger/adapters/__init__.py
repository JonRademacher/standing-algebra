"""Runtime adapter for the framework-neutral Boundary Ledger gate."""
from __future__ import annotations

from functools import wraps
from typing import Any, Callable, Mapping

from ..runtime import RuntimeGate


class CallableToolAdapter:
    """Bind existing Python callables to a gate without changing their signatures.

    `caller_provider` must return an identity from authenticated host context. The
    adapter intentionally requires fresh observations at each invocation.
    """

    def __init__(self, gate: RuntimeGate, caller_provider: Callable[[], str]):
        self.gate = gate
        self.caller_provider = caller_provider

    def bind(self, target: str, resource: str, operation: str) -> Callable[..., Any]:
        key = (target, resource, operation)
        if key not in self.gate.executors:
            raise KeyError(f"no registered executor for {key!r}")

        @wraps(self.gate.executors[key])
        def guarded(*, payload: Any, observations: list[Mapping[str, Any]], trace_id: str | None = None) -> Any:
            caller = self.caller_provider()
            return self.gate.invoke(caller=caller, target=target, resource=resource,
                                    operation=operation, payload=payload,
                                    observations=observations, trace_id=trace_id)
        return guarded
