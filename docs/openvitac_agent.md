# OpenViTac Interactive Agent Integration

Guide for driving the OpenViTac simulation directly from an interactive coding agent (Codex, Claude Code, Cursor) using TouchMem's tactile API, bypassing the TouchMem evaluation harness.

## Architecture

```
Coding Agent (Codex / Claude Code / Cursor)
   │  Working dir: openvitac_skill/
   │  Imports: from robo import goto_pose, get_tactile_data, get_observation, ...
   ├─ HTTP :8120 ──────────────┐    ┌─ HTTP :8114 (SAM3 text segmentation)
   ▼                           ▼    ▼
OpenViTac Server            SAM3 Server
(launch_openvitac_server.sh, (launch_sam3_server.sh,
 Isaac Sim + GelSight + cuRobo)  2D mask + metric depth back-projection)
```

### Components (`openvitac_skill/`)

- **`robo.py`**: Thin client wrapping `OpenViTacPerceptionApi` (permanently non-privileged; `get_object_pose` always uses SAM3 + depth back-projection). Also exposes agent-only methods (`move_reflexive`, `get_tactile_image`, `get_observation`, `get_ee_pose`, `episode_video`) that are not registered in eval `functions()`.
- **`tools/`**: Task-agnostic primitives (tactile warmup, step logging, snapshots, pixel `zoom`, and SAM3-guided `segmented_zoom`). Motion loops and state checks are written by the agent.
- **`SKILL.md`**: Authoritative agent operating manual (information boundaries, warmup, two-loop control, safety rules).
- **`config.json`**: Task name, `task_description` (accessible as `robo.TASK_DESCRIPTION`), `sam3_prompts`, and server URL. Overridable via `OPENVITAC_TASK`, `OPENVITAC_TASK_DESCRIPTION`, and `OPENVITAC_SERVER_URL`.

## Quick Start

1. **Start both servers** (both run under auto-restart supervisors):

   ```bash
   # Terminal 1: SAM3 server (runs in TouchMem .venv, default GPU 1, port 8114)
   bash scripts/launch_sam3_server.sh 1 8114

   # Terminal 2: OpenViTac server (runs in OpenViTac conda env, default GPU 0, port 8120, seed 1)
   conda activate OpenViTac
   bash scripts/launch_openvitac_server.sh insert_HDMI 8120 0 1
   ```

2. **Launch the coding agent** from `openvitac_skill/` with the following starter prompt:

   ```text
   You are operating a Franka robot arm with GelSight Mini tactile sensors in the OpenViTac simulation (task: <TASK>).

   Your goal is config.json's `task_description` (robo.TASK_DESCRIPTION).

   Read openvitac_skill/SKILL.md and follow it exactly. Then complete the task through the robo API.
   ```

   On first run, the agent performs a tactile warmup and caches it in `openvitac_skill/memory/warmup_<task>.json` (gitignored).

## Mandatory Scene Reset Between Sessions

The agent has no `reset()` API; server state persists across sessions. **Always reset before starting a new agent session**, otherwise recordings, warmup baselines, and arm state are contaminated by the previous run:

```bash
curl -s -X POST http://127.0.0.1:8120/reset
# Or restart the OpenViTac server:
bash scripts/launch_openvitac_server.sh <task> 8120 0 <seed>
```

## Switching Tasks

Update `task`, `task_description`, and `sam3_prompts` together in `openvitac_skill/config.json`, then restart the OpenViTac server for the new task. `sam3_prompts` maps nouns in `task_description` to calibrated discriminative SAM3 phrases (e.g., `"black connector"` instead of bare `"prism"`).

| Task | `task_description` |
|---|---|
| `insert_hdmi` | Insert the prism (HDMI plug) straight down into the slot (HDMI socket) until seated. Keep the gripper closed throughout and descend in small steps; on a jam, lift at most a couple of steps, nudge sideways 1–3 mm, and retry. Confirm seating with a small sideways probe, lift the gripper clear, visually confirm the plug stands in the slot via zoom, and verify with `check_success()`. |
| `insert_hole` | Insert the grasped prism into the tilted hole until it is fully seated. |
| `insert_tube` | Insert the grasped prism into the tilted slot until it is fully seated. |
| `lift_bottle` | Grasp the bottle leaning against the wall, rotate it upright, and release it. |
| `lift_can` | Grasp the can lying on its side, rotate it upright so it stands on the table, and release it. |
| `pull_out_key` | Grasp the key, rotate it in the slot to unlock, and pull it straight out. |
| `put_bottle_in_shelf` | Lift the bottle, maneuver it past the shelf lip, place it into the shelf bay, and release it. |
| `grasp_classify` | Grasp the prism, use tactile sensing to determine whether its surface texture is rough or smooth, and place it on the matching pad: Rough -> orange pad, Smooth -> green pad. |

## Information Boundary

`SKILL.md` restricts the agent to `openvitac_skill/` and API outputs—reading `TouchMem/`, `env_configs/`, or `task_config/` is forbidden so ground-truth labels (e.g., texture/weight) cannot leak. For strict enforcement, run the agent in a container mounting only `openvitac_skill/`.

## Episode Video Replay

The server records composite frames (head + wrist + left/right tactile, 320×1120) before and after every API action (`_record_frame()` in `launch_openvitac_server.py`), writing PNGs immediately to `/tmp/openvitac_frames/openvitac_<task>/<timestamp>/frames/` so frames survive crashes or `SIGKILL`.

- Calling `robo.episode_video()` (or `/reset` / clean shutdown) encodes `episode.mp4` and `index.json` into `outputs/agent/openvitac_<task>/<timestamp>/` and removes the temporary PNGs.
- If the server was killed before finalizing, assemble the video manually:
  ```bash
  python scripts/assemble_openvitac_video.py <episode_dir>   # single episode
  python scripts/assemble_openvitac_video.py <task>          # all episodes for a task
  python scripts/assemble_openvitac_video.py --all           # all episodes (idempotent; --force to rebuild)
  ```
- Environment overrides: `OPENVITAC_RECORD=0` (disable), `OPENVITAC_RECORD_DIR=<dir>` (output dir), `OPENVITAC_FRAMES_DIR=<dir>` (temp PNG dir).

## Action & Error Log

Each episode automatically writes a JSONL trace to `outputs/agent/openvitac_<task>/<timestamp>/openvitac_actions.jsonl` (co-located with `episode.mp4` and `index.json`):

- **Action endpoints** (`move`, `move_delta`, `gripper`, `rotate_gripper`, `reset`): logged on every call with args, status, duration, and left/right tactile depths.
- **Read-only endpoints** (`tactile`, `observation`, `object_pose`, `ee_pose`, `check_success`, `grasp_pose`): logged only on failure.
- **Lifecycle markers**: `evt: "server_start"` and `evt: "reset"`.

Example entry (`t_ms` aligns with `index.json`):

```json
{"t_ms": 1760000000000, "ep": "20260824_230104", "kind": "action", "a": "move_delta", "args": {"dz": -0.005}, "ok": false, "msg": "Motion planning failed", "dur_s": 2.1, "tactile": {"L_depth_mm": 12.3, "R_depth_mm": 0.0}}
```

Quick inspection:

```bash
jq 'select(.ok == false)' outputs/agent/openvitac_<task>/<timestamp>/openvitac_actions.jsonl
jq 'select(.a == "move_delta") | {t_ms, ok, msg}' outputs/agent/openvitac_<task>/<timestamp>/openvitac_actions.jsonl
```

Set `OPENVITAC_ACTION_LOG=<path>` to log to a single fixed file instead. This log is operator-only and inaccessible to the agent.
