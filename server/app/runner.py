"""Run one Ansible playbook at a time and stream what it does.

The server never makes deployment decisions itself: it starts the playbook for a
scenario and reports its output. Published events:

  {"type": "run_started",  "run": RunView}
  {"type": "run_log",      "line": str}                         every output line
  {"type": "run_step",     "kind": "task"|"step"|"reason", "text": str}
  {"type": "run_finished", "run": RunView}                      ok = exit code 0
"""

import asyncio
import json
import os
import re
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from app.models import RunView
from app.scenarios import ScenarioDef

StepKind = Literal["task", "step", "reason"]

_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_TASK = re.compile(r"^TASK \[(?P<name>.+?)\] \*+\s*$")
_REASON = re.compile(r"REASON: (?P<text>[^\"]*)")
_STEP = re.compile(r"STEP: (?P<text>[^\"]*)")


def parse_line(line: str) -> tuple[StepKind, str] | None:
    """Pick the interesting part out of one line of Ansible output, if any."""
    line = _ANSI.sub("", line).rstrip()
    if not line or "{{" in line:  # "{{" = Ansible echoing a task's source after a failure
        return None
    if match := _TASK.match(line):
        name = match["name"].split(" : ", 1)[-1].strip()
        if name.startswith("Announce "):  # these only print a STEP message
            return None
        return ("task", name)
    if match := _REASON.search(line):
        return ("reason", match["text"].strip())
    if match := _STEP.search(line):
        return ("step", match["text"].strip())
    return None


class RunInProgress(Exception):
    """Raised when a scenario is started while another playbook is still running."""


def default_command(playbook: str, extra_vars: dict) -> list[str]:
    return ["uv", "run", "ansible-playbook", f"playbooks/{playbook}", "-e", json.dumps(extra_vars)]


class PlaybookRunner:
    def __init__(
        self,
        ansible_dir: Path,
        publish: Callable[[dict], None],
        command: Callable[[str, dict], list[str]] | None = None,
    ):
        self.ansible_dir = Path(ansible_dir)
        self.publish = publish
        self.command = command or default_command
        self._active: RunView | None = None
        self._task: asyncio.Task | None = None
        self.on_change: Callable[[], None] | None = None  # called when a run starts/finishes

    @property
    def active(self) -> RunView | None:
        return self._active

    async def start(self, defn: ScenarioDef, extra_vars: dict, title: str | None = None) -> RunView:
        if self._active is not None:
            raise RunInProgress(self._active.title)
        run = RunView(
            id=uuid.uuid4().hex[:8],
            scenario_id=defn.id,
            title=title or defn.label,
            started_at=time.time(),
        )
        self._active = run  # claim the slot before any await, so a second start can't race in
        self.publish({"type": "run_started", "run": run})
        self._changed()
        self._task = asyncio.create_task(self._run(run, self.command(defn.playbook, extra_vars)))
        return run

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change()

    async def _run(self, run: RunView, cmd: list[str]) -> None:
        last_reason: str | None = None
        exit_code = -1
        try:
            env = {**os.environ, "ANSIBLE_FORCE_COLOR": "0", "PYTHONUNBUFFERED": "1"}
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.ansible_dir,
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            assert proc.stdout is not None
            async for raw in proc.stdout:
                line = raw.decode(errors="replace").rstrip("\n")
                self.publish({"type": "run_log", "line": line})
                parsed = parse_line(line)
                if parsed is None:
                    continue
                kind, text = parsed
                if kind == "reason":
                    if text == last_reason:  # Ansible repeats each failure message
                        continue
                    last_reason = text
                self.publish({"type": "run_step", "kind": kind, "text": text})
            exit_code = await proc.wait()
        except Exception as exc:  # command missing, etc.
            last_reason = last_reason or f"could not run playbook: {exc}"
            self.publish({"type": "run_step", "kind": "reason", "text": last_reason})
        finally:
            finished = run.model_copy(update={
                "finished_at": time.time(),
                "ok": exit_code == 0,
                "reason": None if exit_code == 0 else last_reason,
            })
            self._active = None
            self.publish({"type": "run_finished", "run": finished})
            self._changed()
