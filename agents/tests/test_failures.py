"""What a failed model run says downstream (design_timeouts.md T6).

Built from the real pydantic-ai exceptions, not from strings: the old CLI test
fed in the name `ModelTimeoutError`, and kept passing for weeks after
pydantic-ai stopped raising it.
"""

from __future__ import annotations

from meeting_agents.failures import MODEL_TIMEOUT, failure_reason, is_model_timeout
from pydantic_ai.exceptions import FallbackExceptionGroup, ModelAPIError, ModelHTTPError


def timed_out() -> ModelAPIError:
    # What openai's APITimeoutError becomes in pydantic-ai (models/openai.py).
    return ModelAPIError(model_name="gpt-6-luna", message="Request timed out.")


def test_one_timeout_without_a_chain():
    """Today's shape, and the one the 2026-12-05 stall produced."""
    assert failure_reason(timed_out()) == f"{MODEL_TIMEOUT} (it timed out once)"


def test_a_chain_that_timed_out_twice_still_says_timed_out():
    """S1, scenario C: the group's own message has no "timed out" in it."""
    group = FallbackExceptionGroup("All models from FallbackModel failed", [timed_out(), timed_out()])
    reason = failure_reason(group)
    assert reason == f"{MODEL_TIMEOUT} (it timed out twice)"
    assert is_model_timeout(reason)


def test_a_chain_that_failed_differently_names_each_failure_once():
    rate_limited = ModelHTTPError(status_code=429, model_name="gpt-6-luna", body="slow down")
    group = FallbackExceptionGroup("All models from FallbackModel failed", [timed_out(), rate_limited])
    reason = failure_reason(group)
    assert not is_model_timeout(reason)
    assert reason.count("ModelAPIError") == 1 and "ModelHTTPError" in reason
    assert "FallbackExceptionGroup" not in reason


def test_any_other_failure_is_named_as_before():
    assert failure_reason(ValueError("no canned answer")) == "ValueError: no canned answer"
