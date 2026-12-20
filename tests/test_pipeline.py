import json

import pytest

from voice_agent.audit import AuditLog
from voice_agent.errors import StopListening, ToolError
from voice_agent.pipeline import Agent
from voice_agent.policy.engine import PolicyEngine
from voice_agent.risk import Risk
from voice_agent.router import Route
from voice_agent.tools.base import ToolContext, ToolResult, ToolSpec
from voice_agent.tools.registry import ToolRegistry

_UNSET = object()


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class StubRouter:
    def __init__(self, route):
        self._route = route

    def route(self, text, latency=None):
        return self._route

    def examples(self):
        return []


class FakeConfirmer:
    def __init__(self, approve=True, pin="1234"):
        self.approve = approve
        self.pin = pin
        self.confirm_calls = 0
        self.pin_calls = 0

    def confirm(self, tool, args):
        self.confirm_calls += 1
        return self.approve

    def request_pin(self, tool, args):
        self.pin_calls += 1
        return self.pin


def build(
    tmp_path,
    make_config,
    fake_platform,
    logger,
    *,
    risk=Risk.LOW,
    route=_UNSET,
    confirmer=None,
    pin="1234",
    dry_run=False,
    handler=None,
):
    config = make_config({"agent": {"dry_run": dry_run}})
    audit = AuditLog(tmp_path / "audit.jsonl")
    registry = ToolRegistry()
    executed = []

    def _handler(ctx, args):
        executed.append(args)
        return ToolResult(ok=True, message="done")

    registry.register(
        ToolSpec(
            name="demo",
            description="demo",
            schema={
                "type": "object",
                "properties": {"x": {"type": "string"}},
                "required": ["x"],
                "additionalProperties": False,
            },
            risk=risk,
            handler=handler or _handler,
        )
    )
    policy = PolicyEngine(config, audit, secret_getter=lambda: pin, clock=Clock())
    context = ToolContext(
        config=config, platform=fake_platform, audit=audit, logger=logger, dry_run=dry_run
    )
    agent = Agent(
        config=config,
        router=StubRouter(Route("demo", {"x": "1"}) if route is _UNSET else route),
        registry=registry,
        policy=policy,
        confirmer=confirmer or FakeConfirmer(),
        audit=audit,
        logger=logger,
        context=context,
    )
    return agent, executed, audit


def test_low_risk_runs_without_confirmation(tmp_path, make_config, fake_platform, logger):
    confirmer = FakeConfirmer()
    agent, executed, _ = build(
        tmp_path, make_config, fake_platform, logger, confirmer=confirmer
    )
    outcome = agent.handle("do it")
    assert outcome.status == "ok"
    assert executed == [{"x": "1"}]
    assert confirmer.confirm_calls == 0


def test_medium_risk_is_cancelled_without_confirmation(tmp_path, make_config, fake_platform, logger):
    confirmer = FakeConfirmer(approve=False)
    agent, executed, _ = build(
        tmp_path, make_config, fake_platform, logger, risk=Risk.MEDIUM, confirmer=confirmer
    )
    outcome = agent.handle("do it")
    assert confirmer.confirm_calls == 1
    assert executed == []
    assert outcome.message == "cancelled"


def test_medium_risk_runs_when_confirmed(tmp_path, make_config, fake_platform, logger):
    confirmer = FakeConfirmer(approve=True)
    agent, executed, _ = build(
        tmp_path, make_config, fake_platform, logger, risk=Risk.MEDIUM, confirmer=confirmer
    )
    assert agent.handle("do it").status == "ok"
    assert executed == [{"x": "1"}]


def test_high_risk_needs_confirmation_and_pin(tmp_path, make_config, fake_platform, logger):
    confirmer = FakeConfirmer(approve=True, pin="wrong")
    agent, executed, _ = build(
        tmp_path, make_config, fake_platform, logger, risk=Risk.HIGH, confirmer=confirmer
    )
    outcome = agent.handle("do it")
    assert confirmer.confirm_calls == 1
    assert confirmer.pin_calls == 1
    assert executed == []
    assert outcome.status == "error"


def test_high_risk_runs_with_correct_pin(tmp_path, make_config, fake_platform, logger):
    confirmer = FakeConfirmer(approve=True, pin="1234")
    agent, executed, _ = build(
        tmp_path, make_config, fake_platform, logger, risk=Risk.HIGH, confirmer=confirmer
    )
    assert agent.handle("do it").status == "ok"
    assert executed == [{"x": "1"}]


def test_high_risk_locks_out_after_repeated_wrong_pins(tmp_path, make_config, fake_platform, logger):
    confirmer = FakeConfirmer(approve=True, pin="wrong")
    agent, executed, _ = build(
        tmp_path, make_config, fake_platform, logger, risk=Risk.HIGH, confirmer=confirmer
    )
    for _ in range(3):
        agent.handle("do it")
    confirmer.pin = "1234"
    outcome = agent.handle("do it")
    assert executed == []
    assert "locked out" in outcome.message


def test_dry_run_does_not_execute(tmp_path, make_config, fake_platform, logger):
    agent, executed, _ = build(
        tmp_path, make_config, fake_platform, logger, dry_run=True, risk=Risk.HIGH
    )
    outcome = agent.handle("do it")
    assert executed == []
    assert "[dry run]" in outcome.message


def test_unknown_tool_is_reported(tmp_path, make_config, fake_platform, logger):
    agent, executed, _ = build(
        tmp_path, make_config, fake_platform, logger, route=Route("nope", {})
    )
    outcome = agent.handle("do it")
    assert outcome.status == "error"
    assert "unknown tool" in outcome.message
    assert executed == []


def test_malformed_args_never_reach_the_handler(tmp_path, make_config, fake_platform, logger):
    agent, executed, _ = build(
        tmp_path, make_config, fake_platform, logger, route=Route("demo", {"x": 5})
    )
    outcome = agent.handle("do it")
    assert outcome.status == "error"
    assert "invalid command" in outcome.message
    assert executed == []


def test_tool_error_is_caught(tmp_path, make_config, fake_platform, logger):
    def failing(ctx, args):
        raise ToolError("nope")

    agent, _, _ = build(
        tmp_path, make_config, fake_platform, logger, handler=failing
    )
    outcome = agent.handle("do it")
    assert outcome.status == "error"
    assert outcome.message == "nope"


def test_unexpected_tool_crash_is_caught(tmp_path, make_config, fake_platform, logger):
    def crashing(ctx, args):
        raise RuntimeError("boom")

    agent, _, _ = build(
        tmp_path, make_config, fake_platform, logger, handler=crashing
    )
    outcome = agent.handle("do it")
    assert outcome.status == "error"
    assert "unexpectedly" in outcome.message


def test_kill_phrase_raises_stop(tmp_path, make_config, fake_platform, logger):
    agent, executed, _ = build(tmp_path, make_config, fake_platform, logger)
    with pytest.raises(StopListening):
        agent.handle("stop listening")
    assert executed == []


def test_no_route_is_reported(tmp_path, make_config, fake_platform, logger):
    agent, _, _ = build(
        tmp_path, make_config, fake_platform, logger, route=None
    )
    outcome = agent.handle("blah")
    assert outcome.status == "error"
    assert "didn't understand" in outcome.message


def test_should_cancel_prevents_execution(tmp_path, make_config, fake_platform, logger):
    agent, executed, _ = build(tmp_path, make_config, fake_platform, logger)
    outcome = agent.handle("do it", should_cancel=lambda: True)
    assert executed == []
    assert outcome.message == "cancelled"


def test_every_step_is_audited(tmp_path, make_config, fake_platform, logger):
    agent, _, audit = build(tmp_path, make_config, fake_platform, logger)
    agent.handle("do it")
    events = [
        json.loads(line)["event"]
        for line in audit.path.read_text(encoding="utf-8").splitlines()
    ]
    assert events == ["command_heard", "tool_call_planned", "policy_decision", "tool_result"]
