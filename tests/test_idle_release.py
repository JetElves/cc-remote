"""Idle Claude processes are released and resumed without losing anything."""
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from cc_remote.protocol import (
    ClearGoal, OpenBtw, Query, SetGoal, SetModel, ToolUse,
)
from cc_remote.wrapper import idle_release
from cc_remote.wrapper import machine as machine_module
from tests.test_multisession import _mk_ctx, _mk_machine


HOUR = 3600.0


def _claude(machine, name="idle"):
    machine.cfg.claude_idle_release_minutes = 60
    ctx = _mk_ctx(name, f"{name}-session")
    ctx.engine = "claude"
    ctx.sdk = SimpleNamespace(disconnect=AsyncMock())
    machine.sessions[name] = ctx
    return ctx


class _FreshClaude:
    permission_mode = "bypassPermissions"
    effort = applied_effort = model = None

    def __init__(self, *_args, **_kwargs):
        pass

    @staticmethod
    def preflight(_binary):
        return None

    async def connect(self, **_kwargs):
        return None

    async def disconnect(self):
        return None


@pytest.mark.asyncio
async def test_idle_claude_process_is_released_only_after_the_full_window():
    machine, _ = _mk_machine()
    ctx = _claude(machine)
    viewed = _claude(machine, "viewed")
    machine.focused_sid = viewed.key
    await machine._release_idle_claude_processes(0.0)  # clock starts
    await machine._release_idle_claude_processes(HOUR - 1)
    assert ctx.key in machine.sessions
    await machine._release_idle_claude_processes(HOUR)
    assert ctx.key not in machine.sessions and viewed.key in machine.sessions
    ctx.sdk.disconnect.assert_awaited_once()
    exited, cwd = machine._released_claude_sessions[ctx.key]
    assert exited.result() is True and cwd == ctx.cwd
    await machine._command_scheduler.close()


@pytest.mark.asyncio
async def test_new_traffic_restarts_the_idle_window():
    machine, _ = _mk_machine()
    ctx = _claude(machine)
    for now in (0.0, 60.0):
        await machine._release_idle_claude_processes(now)
    ctx.next_seq()
    await machine._release_idle_claude_processes(HOUR + 60.0)
    await machine._release_idle_claude_processes(HOUR + 120.0)
    assert ctx.key in machine.sessions
    await machine._command_scheduler.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("protected", [
    "running", "queue", "timer", "codex", "broker", "service", "disabled",
])
async def test_idle_release_leaves_processes_it_cannot_safely_recreate(protected):
    machine, _ = _mk_machine()
    ctx = _claude(machine)
    if protected == "running":
        ctx.state = "running"
    elif protected == "queue":
        ctx.queued_queries.append(Query(prompt="queued", msg_id="pending"))
    elif protected == "timer":
        ctx.claude_holds_process_state = True
    elif protected == "codex":
        ctx.engine = "codex"
    elif protected == "broker":
        ctx.sdk.is_claude_broker = True
    elif protected == "service":
        machine.cfg.claude_service_socket = "/run/claude.sock"
    else:
        machine.cfg.claude_idle_release_minutes = 0
    for now in (0.0, 60.0, 10 * HOUR):
        await machine._release_idle_claude_processes(now)
    assert machine.sessions[ctx.key] is ctx
    ctx.sdk.disconnect.assert_not_awaited()
    await machine._command_scheduler.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("tool,arguments,held", [
    ("CronCreate", {}, True),
    ("ScheduleWakeup", {}, True),
    ("Monitor", {}, True),
    ("Bash", {"command": "serve", "run_in_background": True}, True),
    ("Bash", {"command": "ls"}, False),
    ("Read", {"file_path": "/tmp/x"}, False),
])
async def test_tools_that_live_inside_the_process_pin_it(tool, arguments, held):
    machine, _ = _mk_machine()
    ctx = _claude(machine)
    await machine._emit(ctx, ToolUse(
        message_id="m", tool_use_id="t", tool=tool, input=arguments))
    assert ctx.claude_holds_process_state is held
    await machine._command_scheduler.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("command", [
    SetModel(sid="idle", model="claude-sonnet-5"),
    OpenBtw(sid="idle", request_id="r", client_id="c"),
    SetGoal(sid="idle", objective="ship"),
    ClearGoal(sid="idle"),
], ids=lambda command: command.type)
async def test_session_control_resumes_a_released_session(monkeypatch, command):
    machine, _ = _mk_machine()
    _claude(machine)
    resumed = AsyncMock(return_value=None)
    monkeypatch.setattr(machine, "_resume_released_claude_session", resumed)
    for now in (0.0, 60.0, 2 * HOUR):
        await machine._release_idle_claude_processes(now)
    await machine._handle(command)
    resumed.assert_awaited_once_with("idle")
    await machine._command_scheduler.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("low,released", [(True, True), (False, False)])
async def test_low_memory_shortens_the_idle_window(monkeypatch, low, released):
    machine, _ = _mk_machine()
    ctx = _claude(machine)
    monkeypatch.setattr(machine_module, "memory_is_low", lambda: low)
    for now in (0.0, 5 * 60.0):
        await machine._release_idle_claude_processes(now)
    assert (ctx.key not in machine.sessions) is released
    await machine._command_scheduler.close()


@pytest.mark.parametrize("available,low", [(100, True), (600, False), (None, False)])
def test_memory_pressure_comes_from_meminfo(monkeypatch, tmp_path, available, low):
    meminfo = tmp_path / "meminfo"
    if available is not None:
        meminfo.write_text(f"MemTotal: 1000 kB\nMemAvailable: {available} kB\n")
    monkeypatch.setattr(idle_release, "_MEMINFO", meminfo)
    assert idle_release.memory_is_low() is low


def test_a_transcript_stamp_changes_when_someone_else_writes(tmp_path):
    path = tmp_path / "session.jsonl"
    path.write_text("{}\n")
    before = idle_release.transcript_stamp(str(path))
    assert before == idle_release.transcript_stamp(str(path))
    with path.open("a") as handle:
        handle.write("{}\n")
    assert idle_release.transcript_stamp(str(path)) != before
    assert idle_release.transcript_stamp(None) is None
    assert idle_release.transcript_stamp(str(tmp_path / "missing.jsonl")) is None
