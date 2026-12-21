"""Run the local API and manage its Railway tunnel when needed."""

import json
import os
from pathlib import Path
import subprocess
import sys

from api.database.dev_tunnel import database_connection, stop_process_group


def main():
    if sys.argv[1:] == ["--database"]:
        from database_viewer import launch
        return launch()

    # A local opt-in, never part of the deployed API or the Next.js environment.
    config = Path.home() / ".config/babeling/catalog-mirror"
    if config.is_file() and not os.getenv("CATALOG_BUCKET_RELEASES"):
        pins = Path(config.read_text(encoding="utf-8").strip()).expanduser().resolve()
        if pins.name not in {"releases.json", "reader-pins.json"} or not pins.is_file():
            raise RuntimeError(f"Invalid catalog mirror path in {config}")
        releases = pins.read_text(encoding="utf-8")
        # Candidates can be nested one level deeper than editorial releases.
        key = next(iter(json.loads(releases).values()))["key"]
        root = next((base for base in pins.parents if (base / key).is_file()), None)
        if root is None:
            raise RuntimeError(f"Missing catalog manifest for {pins}")
        os.environ["CATALOG_BUCKET_RELEASES"] = releases
        os.environ["BABELING_CATALOG_MIRROR"] = str(root)
        print(f"Using local catalog mirror: {pins}", flush=True)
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
