#!/usr/bin/env python3
"""Monitor the current catalog locally. Invoke a Codex repair session only on a confirmed fault."""
import argparse
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from watch_catalog import ROOT, RUN, Reports, coordinator_runtimes


@dataclass
class Build:
    name: str
    bundles: str
    log: str
    audit: str
    books: set
    reports: Reports = field(default_factory=lambda: Reports({}))
    last_progress: float = field(default_factory=time.monotonic)
    counts: tuple = ()
    overdue: bool = False
    terminal_ids: set = field(default_factory=set)
    next_probe: float = 0
    suspected: str = ""
    since: float = 0

    def check(self, runtimes, processes, now):
        folder = RUN / self.bundles
        path = RUN / self.log
        if path.exists():
            self.reports.read(path)
        if all((folder / b / "complete.json").is_file() for b in self.books):
            report = RUN / self.audit
            if report.exists():
                rows = json.loads(report.read_text())
                if {r["book"] for r in rows} == self.books and all(
                    r["status"] == "complete" and not any(r["counts"][k] for k in
                    ("pending_files", "blocked_pages", "translation_files","alignment_files")) for r in rows
                ):
                    return "complete", ""
                return "audit", "Final audit contains unresolved findings"
            if self.audit in processes or folder in runtimes:
                return "healthy", ""
            return "audit", "Completed bundles have no running or finished audit"
        if folder not in runtimes:
            return "stopped", "Coordinator exited before all expected books finished"
        if not path.exists() or time.time() - path.stat().st_mtime > 600:
            return "silent", "No coordinator log heartbeat for ten minutes"
        s = self.reports.summary
        if not s:
            return "healthy", ""
        if self.counts != s[1:]:
            self.counts = s[1:]
            self.last_progress = now
            self.terminal_ids.clear()
            self.overdue = False
        if now - self.last_progress < 1200:
            return "healthy", ""
        if s[3] > s[5]:
            return "alignment", "Saved translations await alignment with no progress for twenty minutes"
        # A long wait for Batch output is normal. Check only when local progress is flat.
        if now >= self.next_probe:
            from openai import OpenAI
            ids = {job["name"] for slug in self.books for p in [folder / slug / "pending.json"]
                   if p.exists() for job in json.loads(p.read_text())}
            if not ids:
                return "idle", "No pending batches or progress with unfinished books"
            terminal = set()
            for job in OpenAI(timeout=20, max_retries=1).batches.list(limit=100):
                if job.id in ids:
                    ids.remove(job.id)
                    if job.status in ("completed", "failed", "expired", "cancelled"):
                        terminal.add(job.id)
                if not ids:
                    break
            self.overdue = bool(self.terminal_ids & terminal)
            self.terminal_ids = terminal
            self.next_probe = now + 600
        if self.overdue:
            return "uncollected", "Terminal OpenAI batches remained uncollected across two ten-minute checks"
        return "healthy", ""


def builds():
    return [
        Build(name, folder, log, audit, {b["id"] for b in json.loads(selection.read_text())})
        for name, folder, log, audit, selection in [
            ("main", "bundles", "run.log", "quality-report.json", ROOT/"scripts/proposed_catalog_47.json"),
            ("replacement", "carryover-bundles", "replacement.log", "replacement-quality.json", RUN/"replacement-selection.json"),
        ]
    ]


def log(message):
    print(datetime.now().astimezone().isoformat(timespec="seconds"), message, flush=True)


def alert():
    subprocess.run(["osascript", "-e", 'display notification "Inspect work/catalog-50-proposed/guard.log" with title "Babeling catalog needs attention"'], check=False)


def monitor(check_only=False):
    targets = builds()
    attempts = deque()
    notified = set()
    alerts_sent = set()
    while True:
        try:
            runtimes = coordinator_runtimes()
            processes = subprocess.check_output(["ps", "-axo", "command="], text=True)
            states = []
            incidents = []
            now = time.monotonic()
            for b in targets:
                state, reason = b.check(runtimes, processes, now)
                states.append(f"{b.name}: {state}")
                if state != b.suspected:
                    b.suspected, b.since = state, now
                if state in ("healthy", "complete"):
                    alerts_sent = {key for key in alerts_sent if key[0] != b.name}
                    notified = {key for key in notified if key[0] != b.name}
                elif (state == "uncollected" or now - b.since >= 60) and (b.name,state) not in notified:
                    incidents.append((b.name,state,reason))
                elif (b.name,state) in notified and (b.name,state) not in alerts_sent and now - b.since >= 120:
                    alerts_sent.add((b.name,state))
                    log(f"Needs attention after repair: {b.name}: {reason}")
                    alert()
            status = ", ".join(states)
            (RUN/"guard-status.txt").write_text(f"{datetime.now().astimezone().isoformat()} {status}\n")
            if check_only or all(b.suspected == "complete" for b in targets):
                log(status)
                return
            if incidents:
                while attempts and now - attempts[0] > 3600:
                    attempts.popleft()
                if len(attempts) >= 3:
                    if ("limit",) not in alerts_sent:
                        alerts_sent.add(("limit",))
                        log("Repeated failures: repair rate limit reached")
                        alert()
                else:
                    attempts.append(now)
                    notified.update((name,state) for name,state,_ in incidents)
                    repair(incidents)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            log(f"Monitor check failed: {type(exc).__name__}: {exc}")
        except Exception as exc:
            # Provider monitoring failures alone should never trigger paid repair turns.
            log(f"Monitor check unavailable: {type(exc).__name__}")
        if check_only:
            raise SystemExit(1)
        time.sleep(30)


def repair(incidents):
    detail = "; ".join(f"{name}: {reason}" for name,_,reason in incidents)
    log("Waking Codex: " + detail)
    prompt = f"""The user authorized event-driven repair of their Babeling catalog. Guard observed: {detail}.
Recheck live state before changing anything. Work only on work/catalog-50-proposed's current main and replacement builds.
Diagnose and fix recoverable faults, resume only stopped affected coordinators with their existing run.sh or run-replacement.sh
and append to the corresponding run.log or replacement.log. Preserve locks, batch ledgers, validated results, current
Luna prompt and verified epoch-3 student. Do not publish, cancel unrelated work, start duplicate jobs, or modify the
guard. Verify progress after repair. If healthy or waiting for OpenAI, exit promptly. If blocked, record what needs
the user's attention. End your turn after recovery; the local guard handles subsequent monitoring."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    logfile = RUN / f"guard-repair-{stamp}.log"
    with logfile.open("w") as out:
        result = subprocess.run([shutil.which("codex") or "codex","exec","-s","workspace-write",
                                 "-c","sandbox_workspace_write.network_access=true","-o",
                                 str(RUN/f"guard-result-{stamp}.txt"),prompt],
                                cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
    log(f"Repair session exited {result.returncode}; see {logfile.name}")
    if result.returncode:
        alert()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="One read-only health check; never call Codex")
    args = parser.parse_args()
    if not args.check:
        lock = (RUN/"guard.lock").open("a")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        log(f"Local monitor started (PID {os.getpid()})")
    monitor(args.check)
