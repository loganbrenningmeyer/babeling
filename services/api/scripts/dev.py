"""Run the local API and manage its Railway tunnel when needed."""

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
REPO_ROOT = Path(__file__).resolve().parents[3]


def tunnel_port_is_open():
    try:
        with socket.create_connection((TUNNEL_HOST, TUNNEL_PORT), timeout=1):
            return True
    except OSError:
        return False


def wait_for_database(url, tunnel):
    engine = create_engine(url, connect_args={"connect_timeout": 2})
    deadline = time.monotonic() + 30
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
                return
            except OperationalError:
                time.sleep(0.5)
    finally:
        engine.dispose()
    raise RuntimeError(
        f"Postgres did not become reachable on {TUNNEL_HOST}:{TUNNEL_PORT}. "
        "Check DATABASE_URL and the Railway tunnel."
    )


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


def main():
    api_command = [
        sys.executable, "-m", "uvicorn", "api.main:app",
        "--reload", "--port", os.environ.get("BABELING_API_PORT", "8000"), "--app-dir", "src", *sys.argv[1:],
    ]
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("Set DATABASE_URL before starting the API.")
    try:
        url = make_url(database_url)
    except (ArgumentError, ValueError):
        raise RuntimeError("DATABASE_URL is invalid.") from None
    if (
        url.get_backend_name() != "postgresql"
        or url.host not in (TUNNEL_HOST, "localhost")
        or url.port != TUNNEL_PORT
    ):
        os.execv(sys.executable, api_command)

    signal.signal(signal.SIGTERM, exit_on_termination)
    tunnel = None
    api = None
    try:
        if not tunnel_port_is_open():
            print(f"Opening Railway Postgres tunnel on port {TUNNEL_PORT}...", flush=True)
            try:
                tunnel = subprocess.Popen(
                    ["railway", "connect", "Postgres", "--tunnel-only", "--port", str(TUNNEL_PORT)],
                    cwd=REPO_ROOT,
                    stdin=subprocess.DEVNULL,
                    # Railway prints database credentials in its startup output.
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except FileNotFoundError:
                raise RuntimeError("Install and sign in to the Railway CLI to start the tunnel.") from None

        wait_for_database(url, tunnel)
        print("Postgres is ready. Starting the API...", flush=True)
        api = subprocess.Popen(api_command, start_new_session=True)
        while tunnel is None or tunnel.poll() is None:
            try:
                return api.wait(timeout=1)
            except subprocess.TimeoutExpired:
                continue
        raise RuntimeError("The Railway tunnel closed. Restart the dev command to reconnect.")
    finally:
        if api is not None:
            stop_process_group(api)
        # Clean up only the tunnel owned by this invocation.
        if tunnel is not None:
            stop_tunnel(tunnel)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        sys.exit(130)
