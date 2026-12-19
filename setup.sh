#!/bin/bash
# Creates .venv and installs the requirements matching the detected hardware.
set -e

PYTHON_CMD=""
for candidate in python3.12 python3.11 python3.10 python3; do
    if command -v "$candidate" &> /dev/null; then PYTHON_CMD="$candidate"; break; fi
done
if [ -z "$PYTHON_CMD" ]; then
    echo "ERROR: Python 3.10+ not found."; exit 1
fi
if ! $PYTHON_CMD -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    echo "ERROR: Python 3.10+ required, found $($PYTHON_CMD --version)"; exit 1
fi
echo "Using $($PYTHON_CMD --version)"

[ -d ".venv" ] || $PYTHON_CMD -m venv .venv
source .venv/bin/activate
pip install --upgrade pip > /dev/null

OS=$(uname -s)
ARCH=$(uname -m)
if [ "$OS" = "Darwin" ] && [ "$ARCH" = "arm64" ]; then
    REQ=requirements/mac.txt
elif [ "$OS" = "Linux" ] && command -v nvidia-smi &> /dev/null; then
    REQ=requirements/nvidia.txt
else
    REQ=requirements/docker.txt   # CPU
fi

echo "Installing $REQ"
pip install -r "$REQ"

echo
echo "Done. Next steps:"
echo "  source .venv/bin/activate"
echo "  cp .env.example .env      # then edit if needed (MongoDB must be running)"
echo "  python app/main.py"
