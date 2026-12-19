#!/usr/bin/env bash
# Train every Microquack policy from scratch, one job after another, unattended:
#
#   1. smoke_test.py: the robot loads, stands and moves in Isaac Lab (stops the queue if not)
#   2. Microquack-Walk-v0 from random weights
#   3. Microquack-Rough-v0 and Microquack-Run-v0, each a new run starting from the finished walker
#   4. Microquack-Sit-v0 and Microquack-GetUp-v0 from random weights
#   5. ONNX export and a play video of each final checkpoint
#
#   ./train_queue.sh                         # the whole queue, 4096 robots per job
#   ./train_queue.sh --walk10d               # only the independent-head experiment, no 14D warm start
#   NUM_ENVS=2048 ./train_queue.sh           # less GPU memory
#   WALK_ITERS=300 ROUGH_ITERS=0 RUN_ITERS=0 SIT_ITERS=0 GETUP_ITERS=0 ./train_queue.sh   # a short walk only; 0 skips a job
#   WALK_ITERS=0 ROUGH_ITERS=0 RUN_ITERS=0 ./train_queue.sh     # sitting and getting up only
#   VIDEO=0 ./train_queue.sh                 # no MP4s (GPUs without RT cores)
#
# Same on the GPU server (bash, after setup_server.sh) and on a Windows PC (Git Bash, after the
# same script). Keep it running after logout with tmux or nohup. Everything is logged to
# runs/queue_<date>.log; each job writes its usual runs/<task>_<date>/ folder.
set -euo pipefail
if (( $# > 1 )) || [[ $# == 1 && "$1" != "--walk10d" ]]; then
    echo "usage: ./train_queue.sh [--walk10d]" >&2
    exit 2
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
POLICY_DIR="$(cd "$HERE/../../policy" && pwd)"
cd "$POLICY_DIR"
NUM_ENVS="${NUM_ENVS:-4096}"
WALK_ITERS="${WALK_ITERS:-1500}"
ROUGH_ITERS="${ROUGH_ITERS:-1500}"
RUN_ITERS="${RUN_ITERS:-1000}"
SIT_ITERS="${SIT_ITERS:-1500}"
GETUP_ITERS="${GETUP_ITERS:-1500}"
VIDEO="${VIDEO:-1}"
mkdir -p runs
LOG="runs/queue_$(date +%Y-%m-%d_%H-%M-%S).log"
exec > >(tee -a "$LOG") 2>&1
trap 'status=$?; [ $status -eq 0 ] || printf "\n[%s] == queue stopped: exit %s at line %s\n" "$(date "+%m-%d %H:%M:%S")" "$status" "$LINENO"' EXIT

stamp() { printf '\n[%s] == %s\n' "$(date '+%m-%d %H:%M:%S')" "$*"; }
newest() { ls -td runs/"$1"_* 2>/dev/null | head -n1 || true; }  # empty when the task has no run yet
video_flag() { [ "$VIDEO" = "1" ] && echo "--video" || true; }

train() {  # task iterations [init checkpoint]
    local task="$1" iters="$2" init="${3:-}" before after
    [ "$iters" -gt 0 ] || { stamp "$task: skipped"; return 0; }
    before="$(newest "$task")"
    stamp "$task: $iters iterations, $NUM_ENVS envs${init:+, starting from $init}"
    "$HERE/run.sh" claude_policy.py --task "$task" --num_envs "$NUM_ENVS" --iterations "$iters" ${init:+--init "$init"}
    after="$(newest "$task")"
    [ -n "$after" ] && [ "$after" != "$before" ] || { echo "no new run folder for $task" >&2; exit 1; }
    local final
    final="$(ls -t "$after"/model_*.pt | head -n1)"
    stamp "$task: done, $final"
    "$HERE/run.sh" claude_policy.py --export "$final"
    if [ "$VIDEO" = "1" ]; then
        "$HERE/run.sh" claude_policy.py --play "$final" --video
    fi
    LAST="$final"
}

if [[ ${1:-} == "--walk10d" ]]; then
    stamp "Walk10D smoke test"
    "$HERE/run.sh" smoke_test.py --task Microquack-Walk10D-v0 $(video_flag)
    train Microquack-Walk10D-v0 "${WALK10D_ITERS:-1500}"
    stamp "Walk10D finished"
    exit 0
fi

stamp "queue start: walk $WALK_ITERS, rough $ROUGH_ITERS, run $RUN_ITERS, sit $SIT_ITERS, getup $GETUP_ITERS iterations; log $LOG"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader || true
stamp "smoke test"
"$HERE/run.sh" smoke_test.py $(video_flag)

LAST=""
train Microquack-Walk-v0 "$WALK_ITERS"
WALK="$LAST"
[ -n "$WALK" ] || [ $((ROUGH_ITERS + RUN_ITERS)) -eq 0 ] || { echo "no walking policy to start the other jobs from" >&2; exit 1; }
train Microquack-Rough-v0 "$ROUGH_ITERS" "$WALK"
train Microquack-Run-v0 "$RUN_ITERS" "$WALK"
train Microquack-Sit-v0 "$SIT_ITERS"
train Microquack-GetUp-v0 "$GETUP_ITERS"
stamp "queue finished"
