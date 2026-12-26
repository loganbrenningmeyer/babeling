"""Supervise a single 20-minute production checkpoint interval from the Mac."""
import fcntl
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2] / "outputs/audio-registry/consolidated/mfa-only"


def stop(proc):
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=6)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()


def main():
    os.chdir(HERE)
    os.umask(0o077)
    lock = (ROOT / "trial.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    for name in ("worker", "quality"):
        with (ROOT / (name + ".lock")).open("a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    start = time.time()
    end = start + 1200
    folder = ROOT / "trial" / str(int(start))
    folder.mkdir(parents=True)
    batch = json.loads((ROOT / "quality.json").read_text())["batch"]
    def snapshot():
        with sqlite3.connect(ROOT / "mfa345.db") as db:
            counts = [db.execute(f"select count(*) from {t}").fetchone()[0] for t in ("alignment", "failure")]
        pages = sorted(p.stat().st_mtime - start for p in (ROOT / batch).glob("*.json") if p.stat().st_mtime >= start)
        return dict(elapsed=time.time()-start, alignments=counts[0], failures=counts[1], pages=pages)
    initial = snapshot()
    print(folder, time.ctime(start), time.ctime(end), flush=True)
    env = dict(os.environ, B4_WORD_WORKERS="6", B4_DEADLINE=str(end-10), B4_MFA_LOCAL_ONLY="0")
    with (folder / "run.log").open("w") as log, (folder / "quality.log").open("w") as audit:
        procs = []
        try:
            for cmd, stream in [(["caffeinate","-i","-t","1200"],log),
                                ([sys.executable,"-u","quality.py","--follow"],audit),
                                (["./process-selected","--all"],log)]:
                procs.append(subprocess.Popen(cmd, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                              stdin=subprocess.DEVNULL, start_new_session=True))
            while time.time() < end:
                if procs[-1].poll() is not None:
                    break
                time.sleep(max(0,min(10,end-time.time())))
        finally:
            for proc in reversed(procs):
                stop(proc)
        result = dict(start=start, initial=initial, final=snapshot(), returncode=procs[-1].returncode)
        (folder / "summary.json").write_text(json.dumps(result))
        subprocess.run([sys.executable,"quality.py"],stdout=audit,stderr=subprocess.STDOUT,check=True)
        print("Stopped", time.ctime(), len(result["final"]["pages"]), flush=True)


if __name__ == "__main__":
    main()
