"""Run the local API and manage its Railway tunnel when needed."""

import os
import subprocess
import sys

from api.database.dev_tunnel import database_connection, stop_process_group


def main():
    api_command = [
        sys.executable, "-m", "uvicorn", "api.main:app",
        "--reload", "--port", os.environ.get("BABELING_API_PORT", "8000"), "--app-dir", "src", *sys.argv[1:],
    ]
    with database_connection() as (url, tunnel):
        if tunnel is None:
            os.execv(sys.executable, api_command)
        print("Postgres is ready. Starting the API...", flush=True)
        api = subprocess.Popen(
            api_command,
            env={**os.environ, "DATABASE_URL": url.render_as_string(hide_password=False)},
            start_new_session=True,
        )
        try:
            while tunnel.poll() is None:
                try:
                    return api.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    continue
            raise RuntimeError("The Railway tunnel closed. Restart the dev command to reconnect.")
        finally:
            stop_process_group(api)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        sys.exit(130)
