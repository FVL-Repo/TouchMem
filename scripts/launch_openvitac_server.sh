#!/bin/bash
# Usage: bash scripts/launch_openvitac_server.sh <task> [port] [gpu_id] [seed] [extra args...]
# Example: bash scripts/launch_openvitac_server.sh lift_can 8120 0 7
#          bash scripts/launch_openvitac_server.sh weight_classify 8120 2 0 --cfg-override weight_label=light

TASK="${1:?Usage: $0 <task> [port] [gpu_id] [seed] [extra args...]}"
PORT="${2:-8120}"
GPU="${3:-0}"
SEED="${4:-0}"

cd "$(dirname "$0")/.."

export PYTHONPATH="${PWD}:${PYTHONPATH:-}"

# OpenViTac root: the source of every served task, sibling directory by
# default, override with OPENVITAC_ROOT.  Deliberately NOT added to PYTHONPATH
# — the server pins it first on sys.path itself (_activate_backing_root) and
# stages its TacEx fork (_prefer_openvitac_tacex).
export OPENVITAC_ROOT="${OPENVITAC_ROOT:-${PWD}/../OpenViTac}"

# Isaac Sim's usdrt scenegraph only supports cuda:0 ("GPUs other than
# cuda:0 are not currently supported").  To run on GPU N, hide the other
# GPUs from CUDA so the chosen one appears as cuda:0 — the same pattern
# OpenViTac's own scripts/collect_data.py uses (--gpu).
export CUDA_VISIBLE_DEVICES="$GPU"

# Supervisor loop (shared with launch_sam3_server.sh, see _supervise.sh): a
# cuRobo hang — which the server's freeze watchdog terminates with SIGKILL
# (exit 137) — auto-respawns the server; Ctrl+C (graceful exit 0) breaks it.
source "$(dirname "$0")/_supervise.sh"
supervise "OpenViTac server" \
    "${OPENVITAC_PYTHON:-${HOME}/miniconda3/envs/OpenViTac/bin/python}" \
    TouchMem/serving/launch_openvitac_server.py \
    --task "$TASK" \
    --port "$PORT" \
    --host 127.0.0.1 \
    --headless \
    --device "cuda:0" \
    --seed "$SEED" \
    "${@:5}"
