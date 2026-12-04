"""Manage the Railway Postgres tunnel for local commands."""

from contextlib import contextmanager
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, OperationalError


TUNNEL_HOST = "127.0.0.1"
TUNNEL_PORT = 15432
REPO_ROOT = Path(__file__).resolve().parents[5]


def tunnel_port_is_open():
    try:
        with socket.create_connection((TUNNEL_HOST, TUNNEL_PORT), timeout=1):
            return True
    except OSError:
        return False


def database_is_ready(url, tunnel=None, timeout=30):
    engine = create_engine(url, connect_args={"connect_timeout": 2})
    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            if tunnel is not None and tunnel.poll() is not None:
                raise RuntimeError(
                    "Railway tunnel exited before connecting. Check Railway CLI "
                    "sign-in, the Babeling project link, and the Postgres service."
                )
            # Check Postgres itself / an open tunnel port may still be starting up.
            try:
                with engine.connect() as connection:
                    connection.exec_driver_sql("SELECT 1")
                return True
            except OperationalError:
                time.sleep(0.5)
    finally:
        engine.dispose()
    return False


def stop_process_group(process):
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=5)
    except ProcessLookupError:
        process.wait()
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def stop_tunnel(tunnel):
    stop_process_group(tunnel)
    # Railway puts its SSH child in a separate process group in the same session.
    processes = subprocess.check_output(["ps", "-A", "-o", "pid=", "-o", "comm="], text=True)
    for entry in processes.splitlines():
        pid, executable = entry.split(maxsplit=1)
        if Path(executable).name != "ssh":
            continue
        try:
            if os.getsid(int(pid)) == tunnel.pid:
                os.kill(int(pid), signal.SIGTERM)
        except ProcessLookupError:
            continue


def exit_on_termination(signum, _frame):
    raise SystemExit(128 + signum)


@contextmanager
def database_connection():
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("Set DATABASE_URL before connecting to Postgres.")
    try:
        url = make_url(database_url)
    except (ArgumentError, ValueError):
        raise RuntimeError("DATABASE_URL is invalid.") from None
    if (
        url.get_backend_name() != "postgresql"
        or url.host not in (TUNNEL_HOST, "localhost")
        or url.port != TUNNEL_PORT
    ):
        yield url, None
        return

    previous_handler = signal.signal(signal.SIGTERM, exit_on_termination)
    tunnel = None
    try:
        port_in_use = tunnel_port_is_open()
        if not port_in_use or not database_is_ready(url, timeout=3):
            if port_in_use:
                with socket.socket() as sock:
                    sock.bind((TUNNEL_HOST, 0))
                    port = sock.getsockname()[1]
                url = url.set(host=TUNNEL_HOST, port=port)
                print(f"Existing listener on {TUNNEL_PORT} failed the database check.", file=sys.stderr, flush=True)
            print(f"Opening Railway Postgres tunnel on port {url.port}...", file=sys.stderr, flush=True)
            try:
                tunnel = subprocess.Popen(
                    ["railway", "connect", "Postgres", "--tunnel-only", "--port", str(url.port)],
                    cwd=REPO_ROOT,
                    stdin=subprocess.DEVNULL,
                    # Railway prints database credentials in its startup output.
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except FileNotFoundError:
                raise RuntimeError("Install and sign in to the Railway CLI to start the tunnel.") from None

            if not database_is_ready(url, tunnel):
                raise RuntimeError(
                    f"Postgres did not become reachable on {url.host}:{url.port}. "
                    "Check DATABASE_URL and the Railway tunnel."
                )
        yield url, tunnel
    finally:
        if tunnel is not None:
            stop_tunnel(tunnel)
        signal.signal(signal.SIGTERM, previous_handler)
