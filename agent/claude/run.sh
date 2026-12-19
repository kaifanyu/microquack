#!/usr/bin/env bash
# Run a Python script inside Isaac Lab's environment (installed by setup_server.sh).
#
#   ./run.sh smoke_test.py --video
#   ./run.sh claude_policy.py --task Microquack-Walk-v0
#   ./run.sh my_ppo.py --whatever
#   ./run.sh -m tensorboard.main --logdir runs --port 6006
#
# Bundled scripts live here. Custom scripts are relative to policy/. The wrapper always asks uv for the same extras;
# note that a plain `uv sync` in the Isaac Lab checkout (no --extra) would uninstall Isaac Sim again.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
POLICY_DIR="$(cd "$HERE/../../policy" && pwd)"
# shellcheck disable=SC1091
if [ -f "$POLICY_DIR/.server_env" ]; then set -a; source "$POLICY_DIR/.server_env"; set +a; fi
ISAACLAB_DIR="${ISAACLAB_DIR:-$HOME/IsaacLab}"
export PATH="$HOME/.local/bin:$PATH"

if [ $# -lt 1 ]; then
    sed -n '2,11p' "$0"
    exit 2
fi
if [ ! -f "$ISAACLAB_DIR/pyproject.toml" ]; then
    echo "Isaac Lab not found at $ISAACLAB_DIR. Run ./setup_server.sh first (or set ISAACLAB_DIR)." >&2
    exit 1
fi
if [ -z "${OMNI_KIT_ACCEPT_EULA:-}" ]; then
    echo "[run.sh] Isaac Sim will ask you to accept the NVIDIA Omniverse License Agreement on its first start." >&2
    echo "         To answer it once for good, read the agreement and put OMNI_KIT_ACCEPT_EULA=YES in $POLICY_DIR/.server_env" >&2
fi

# No display over SSH: run Kit headless (rendering for videos still works).
export HEADLESS="${HEADLESS:-1}"

UV_RUN=(uv run --project "$ISAACLAB_DIR" --extra isaacsim --extra video python)
if [ "$1" = "-m" ]; then
    exec "${UV_RUN[@]}" "$@"
fi
script="$1"
shift
case "$script" in
    /*) ;;
    claude_policy.py|smoke_test.py) script="$HERE/$script" ;;
    *) script="$POLICY_DIR/$script" ;;
esac
exec "${UV_RUN[@]}" "$script" "$@"
