#!/usr/bin/env bash
# One-time setup of Isaac Lab 3.0 + Isaac Sim 6.2: on a headless Linux GPU server (SSH), or on a
# Windows PC with an NVIDIA GPU (run it from Git Bash). Afterwards both work the same way: ./run.sh.
#
#   cd microquack/policy && ./setup_server.sh
#
# What it does:
#   1. checks the machine (Linux: x86_64, NVIDIA driver >= 580.65.06, glibc >= 2.35, Vulkan for rendering;
#      Windows: NVIDIA driver >= 580.88)
#   2. installs uv (to ~/.local/bin) if missing
#   3. clones Isaac Lab v3.0.0 into $ISAACLAB_DIR (default ~/IsaacLab)
#   4. installs Isaac Lab + Isaac Sim + video support into Isaac Lab's own uv environment (tens of GB)
#   5. writes policy/.server_env so run.sh finds Isaac Lab
#
# It does not accept NVIDIA's licence for you: Isaac Sim asks on its first start (see run.sh).
# Re-running is safe; finished steps are skipped.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
POLICY_DIR="$(cd "$HERE/../../policy" && pwd)"
ISAACLAB_DIR="${ISAACLAB_DIR:-$HOME/IsaacLab}"
ISAACLAB_REF="${ISAACLAB_REF:-v3.0.0}"
EXTRAS=(--extra isaacsim --extra video)

say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
warn() { printf '\033[33mWARNING:\033[0m %s\n' "$*" >&2; }
die() { printf '\033[31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }
version_ge() { [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -n1)" = "$2" ]; }

say "1/5 Checking the machine"
case "$(uname -s)" in
    Linux) WINDOWS=0; MIN_DRIVER=580.65.06 ;;
    MINGW* | MSYS* | CYGWIN*) WINDOWS=1; MIN_DRIVER=580.88 ;;
    *) die "Isaac Sim needs Linux or Windows (Git Bash); this is $(uname -s)." ;;
esac
[ "$(uname -m)" = "x86_64" ] || warn "Not x86_64 ($(uname -m)); only x86_64 is covered by this script."
command -v nvidia-smi >/dev/null || die "nvidia-smi not found: no NVIDIA driver visible."
DRIVER="$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -n1 | tr -d '\r')"
GPUS="$(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader | tr -d '\r' | sort | uniq -c | sed 's/^ *//')"
echo "GPU(s): $GPUS"
echo "driver: $DRIVER"
version_ge "$DRIVER" "$MIN_DRIVER" || die "Driver $DRIVER is older than $MIN_DRIVER (needed by Isaac Lab 3.0's CUDA 13 PyTorch). Update the NVIDIA driver first."
if [ "$WINDOWS" = 0 ]; then
    GLIBC="$(ldd --version | head -n1 | grep -oE '[0-9]+\.[0-9]+$' || true)"
    echo "glibc: $GLIBC"
    [ -n "$GLIBC" ] && { version_ge "$GLIBC" "2.35" || warn "glibc $GLIBC < 2.35; the Isaac Sim wheels need Ubuntu 22.04 or newer."; }
    if ! ls /usr/share/vulkan/icd.d/nvidia_icd.json /etc/vulkan/icd.d/nvidia_icd.json >/dev/null 2>&1; then
        warn "No NVIDIA Vulkan ICD file found; rendering (videos) may fail. In Docker, run with NVIDIA_DRIVER_CAPABILITIES=all."
    fi
fi
if echo "$GPUS" | grep -qiE 'A100|H100|H200|B200|V100|A30|P100'; then
    warn "This GPU has no RT cores. Training works, but Isaac Sim's RTX renderer cannot make videos on it."
fi
FREE_GB="$(df -Pk "$(dirname "$ISAACLAB_DIR")" | awk 'NR==2 {print int($4/1048576)}')"
echo "free disk near $ISAACLAB_DIR: ${FREE_GB} GB"
[ "$FREE_GB" -ge 60 ] || warn "Less than 60 GB free; Isaac Sim, its extension cache and uv's cache are large."

say "2/5 uv"
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null; then
    if [ "$WINDOWS" = 1 ]; then
        powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    else
        curl -LsSf https://astral.sh/uv/install.sh | sh
    fi
    export PATH="$HOME/.local/bin:$PATH"
fi
uv --version

say "3/5 Isaac Lab $ISAACLAB_REF in $ISAACLAB_DIR"
if [ -f "$ISAACLAB_DIR/pyproject.toml" ]; then
    echo "already there ($(git -C "$ISAACLAB_DIR" describe --tags --always 2>/dev/null || echo 'not a git checkout'))"
else
    git clone --depth 1 --branch "$ISAACLAB_REF" https://github.com/isaac-sim/IsaacLab.git "$ISAACLAB_DIR"
fi

say "4/5 Installing Isaac Lab + Isaac Sim (${EXTRAS[*]}); the first time takes a while"
(cd "$ISAACLAB_DIR" && uv sync "${EXTRAS[@]}")
uv run --project "$ISAACLAB_DIR" "${EXTRAS[@]}" python -c \
    "import torch, isaaclab, gymnasium; print('torch', torch.__version__, '| CUDA available:', torch.cuda.is_available())"

say "5/5 Writing $POLICY_DIR/.server_env"
chmod +x "$HERE"/*.sh "$POLICY_DIR"/*.sh
if [ -f "$POLICY_DIR/.server_env" ] && grep -q '^ISAACLAB_DIR=' "$POLICY_DIR/.server_env"; then
    sed -i "s|^ISAACLAB_DIR=.*|ISAACLAB_DIR=$ISAACLAB_DIR|" "$POLICY_DIR/.server_env"
else
    echo "ISAACLAB_DIR=$ISAACLAB_DIR" >>"$POLICY_DIR/.server_env"
fi

cat <<EOF

Done. Run the following commands from $POLICY_DIR:
  1. Read NVIDIA's Omniverse License Agreement. Either answer Isaac Sim's prompt on the first run,
     or add this line to $POLICY_DIR/.server_env to accept it for every run:
         OMNI_KIT_ACCEPT_EULA=YES
  2. Check the robot in the simulator (the first start compiles shaders and converts the MJCF: minutes):
         ./run.sh smoke_test.py --video
     It writes runs/smoke/report.json and runs/smoke/videos/*.mp4. Copy videos home with e.g.
         scp server:$POLICY_DIR/runs/smoke/videos/*.mp4 .
  3. Train: ./run.sh claude_policy.py --task Microquack-Walk-v0   (or your own script via ./run.sh)
EOF
