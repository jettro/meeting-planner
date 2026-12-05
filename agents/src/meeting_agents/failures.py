"""What a failed model run says to the people downstream (design_timeouts.md T6).

A specialist turns a run's exception into the `reason` of an `AssignmentFailed`,
and that reason travels: to the coordinator, into a `PlanFailed`, to @Intake's
model and to the terminal. So it must be readable, and a timeout must stay
recognisable as one.

Both broke without anybody noticing. pydantic-ai renamed the error from
`ModelTimeoutError` to `ModelAPIError: Request timed out.`, and the terminal's
hint, which looked for "Timeout", went quiet. And with a fallback chain
(design_timeouts.md T1), a run whose every attempt times out raises a
`FallbackExceptionGroup: All models from FallbackModel failed (2 sub-exceptions)`,
which no longer says "timed out" at all. The reason is now composed here, once,
and the timeout gets a fixed phrase, `MODEL_TIMEOUT`, that the readers match.
"""

from __future__ import annotations

#: The fixed phrase in every reason that comes from a model that did not answer
#: in time. Matched by the terminal and by @Intake, so they don't each have to
#: guess at exception names.
MODEL_TIMEOUT = "the model did not answer in time"

_TIMES = {1: "once", 2: "twice"}


def failure_reason(exc: BaseException) -> str:
    """One line for a failed run: what went wrong, without the exception plumbing."""
    leaves = _leaves(exc)
    if leaves and all(_is_timeout(leaf) for leaf in leaves):
        times = _TIMES.get(len(leaves), f"{len(leaves)} times")
        return f"{MODEL_TIMEOUT} (it timed out {times})"
    if isinstance(exc, BaseExceptionGroup):
        # Every attempt, once each, in order: two different failures both matter.
        return "; ".join(dict.fromkeys(_describe(leaf) for leaf in leaves))
    return _describe(exc)


def is_model_timeout(reason: str) -> bool:
    """Whether a reason says the model did not answer in time."""
    return MODEL_TIMEOUT in reason


def _leaves(exc: BaseException) -> list[BaseException]:
    if isinstance(exc, BaseExceptionGroup):
        return [leaf for sub in exc.exceptions for leaf in _leaves(sub)]
    return [exc]


def _is_timeout(exc: BaseException) -> bool:
    # A timeout reaches us as pydantic-ai's `ModelAPIError("Request timed out.")`
    # (openai's APITimeoutError, wrapped); the others are here for a provider
    # or a path that does not wrap it.
    return isinstance(exc, TimeoutError) or "Timeout" in type(exc).__name__ or "timed out" in str(exc).lower()


def _describe(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"
