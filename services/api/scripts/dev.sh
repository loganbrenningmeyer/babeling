#!/bin/sh
set -e

cd "$(dirname "$0")/.."
export PYTHONPATH="src${PYTHONPATH:+:$PYTHONPATH}"
# Reuse an active Python environment before looking for the Babeling Conda env.
if [ -n "${VIRTUAL_ENV:-}" ]; then
    exec "$VIRTUAL_ENV/bin/python" scripts/dev.py "$@"
fi
if [ -n "${CONDA_PREFIX:-}" ] && [ "${CONDA_DEFAULT_ENV:-}" != "base" ]; then
    exec "$CONDA_PREFIX/bin/python" scripts/dev.py "$@"
fi
if command -v conda >/dev/null 2>&1; then
    conda_base=$(conda info --base)
    . "$conda_base/etc/profile.d/conda.sh"
    conda activate babeling
    exec python scripts/dev.py "$@"
fi
exec python3 scripts/dev.py "$@"
