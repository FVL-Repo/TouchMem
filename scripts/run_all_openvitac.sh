#!/bin/bash
# Batch evaluation across all 18 OpenViTac tactile tasks (served via launch_openvitac_server.sh).
#
# Usage:
#   bash scripts/run_all_openvitac.sh [model] [trials] [gpu]
#
# Examples:
#   bash scripts/run_all_openvitac.sh "openrouter/deepseek/deepseek-r1" 10 0
#   bash scripts/run_all_openvitac.sh "openrouter/deepseek/deepseek-chat-v3-0324" 100 1
#
# Prerequisites:
#   - OpenRouter server running on port 8110
#   - OpenViTac repo available (TouchMem/../OpenViTac or $OPENVITAC_ROOT)
#   - OpenViTac conda environment available

set -euo pipefail

MODEL="${1:-openrouter/deepseek/deepseek-r1}"
TRIALS="${2:-10}"
GPU="${3:-0}"
PORT=8120

TASKS=(
    arm_shadow_piano
    blind_pick
    blind_pick_balls
    bulb_tightening
    can_empty_select
    grasp_classify
    hardness_classify
    insert_hdmi
    insert_hole
    insert_tube
    lift_bottle
    lift_can
    pull_out_key
    put_bottle_in_shelf
    tactile_memory_match
    tension_strap
    weight_classify
    wipe_vase
)

RESULTS_FILE="openvitac_results_$(date +%Y%m%d_%H%M%S).txt"
SERVER_PID=""

stop_server() {
    if [ -z "$SERVER_PID" ]; then
        return
    fi

    # The server launcher starts a shell supervisor, Isaac/Python server, and
    # a watchdog. They run in this dedicated session, so stop the whole
    # process group; killing only the wrapper shell leaves a port-holding
    # Python child behind for the next task.
    kill -- -"$SERVER_PID" 2>/dev/null || true
    for _ in $(seq 1 5); do
        kill -0 "$SERVER_PID" 2>/dev/null || break
        sleep 1
    done
    kill -9 -- -"$SERVER_PID" 2>/dev/null || true
    wait "$SERVER_PID" 2>/dev/null || true
    SERVER_PID=""
}

trap stop_server EXIT
trap 'stop_server; exit 130' INT
trap 'stop_server; exit 143' TERM

echo "OpenViTac Batch Evaluation" | tee -a "$RESULTS_FILE"
echo "Model: $MODEL" | tee -a "$RESULTS_FILE"
echo "Trials per task: $TRIALS" | tee -a "$RESULTS_FILE"
echo "GPU: $GPU" | tee -a "$RESULTS_FILE"
echo "Started: $(date)" | tee -a "$RESULTS_FILE"
echo "" | tee -a "$RESULTS_FILE"

for task in "${TASKS[@]}"; do
    echo "=========================================" | tee -a "$RESULTS_FILE"
    echo "  Task: $task  ($(date +%H:%M:%S))" | tee -a "$RESULTS_FILE"
    echo "=========================================" | tee -a "$RESULTS_FILE"

    # Start OpenViTac server for this task
    echo "[1/3] Starting OpenViTac server..." | tee -a "$RESULTS_FILE"
    # ``setsid`` gives each task a distinct process group, so stop_server can
    # reliably clean up the supervisor, server, and watchdog together.
    setsid bash scripts/launch_openvitac_server.sh "$task" "$PORT" "$GPU" > /tmp/openvitac_server_${task}.log 2>&1 &
    SERVER_PID=$!
    echo "  Server PID: $SERVER_PID" | tee -a "$RESULTS_FILE"

    # Wait for server to be ready
    echo "[2/3] Waiting for server..." | tee -a "$RESULTS_FILE"
    READY=0
    for i in $(seq 1 120); do
        if curl -s "http://127.0.0.1:${PORT}/health" > /dev/null 2>&1; then
            echo "  Server ready after ${i} checks." | tee -a "$RESULTS_FILE"
            READY=1
            break
        fi
        sleep 5
    done

    if [ "$READY" -eq 0 ]; then
        echo "  ERROR: Server did not become ready. Skipping $task." | tee -a "$RESULTS_FILE"
        stop_server
        continue
    fi

    # Run evaluation
    echo "[3/3] Running evaluation ($TRIALS trials)..." | tee -a "$RESULTS_FILE"
    ./.venv/bin/python3 TouchMem/envs/launch.py \
        --config-path "env_configs/openvitac/${task}/openvitac_${task}.yaml" \
        --model "$MODEL" \
        --total-trials "$TRIALS" 2>&1 | tee -a "$RESULTS_FILE"

    # Count results
    OUTPUT_DIR="outputs/$(echo "$MODEL" | tr '/' '_')/openvitac_${task}"
    if [ -d "$OUTPUT_DIR" ]; then
        SUCCESS=$(ls -d "$OUTPUT_DIR"/trial_*_taskcompleted_1 2>/dev/null | wc -l)
        TOTAL=$(ls -d "$OUTPUT_DIR"/trial_* 2>/dev/null | wc -l)
        echo "  Results: $SUCCESS / $TOTAL ($(( SUCCESS * 100 / (TOTAL > 0 ? TOTAL : 1) ))%)" | tee -a "$RESULTS_FILE"
    fi

    # Stop server
    echo "  Stopping server..." | tee -a "$RESULTS_FILE"
    stop_server

    echo "" | tee -a "$RESULTS_FILE"
done

echo "All tasks complete at $(date)!" | tee -a "$RESULTS_FILE"
echo "Results saved to: $RESULTS_FILE"
