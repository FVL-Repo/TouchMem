# OpenViTac Tactile Evaluation

LLM code-generation benchmark on 18 contact-rich tactile manipulation tasks (`env_configs/openvitac/`).

## Architecture

```
LLM -> TouchMem Launcher -> OpenViTac Server (Isaac Sim + GelSight + cuRobo IK)
  ^                       |
  +---- stdout/stderr ----+  (multi-turn feedback)
```

The OpenViTac Server is self-contained (simulation, perception, IK, and tactile sensing) and does not require SAM2, GraspNet, or PyRoki. Non-privileged configs additionally require the SAM3 server.

## Prerequisites

1. Clone the OpenViTac repository as a sibling directory (`TouchMem/../OpenViTac`), or set `OPENVITAC_ROOT` to its path:
   ```bash
   git clone --branch tactile-memory-tasks https://github.com/Apiecehann/OpenTacBench.git OpenViTac
   ```
2. Activate the `OpenViTac` conda environment (contains Isaac Sim). The server prepends OpenViTac's TacEx fork to `sys.path` automatically.

## Launching Servers

### 1. OpenViTac Server (required first)

```bash
conda activate OpenViTac
cd <TouchMem-root>
bash scripts/launch_openvitac_server.sh <task> 8120 0
```

Available tasks (18): `arm_shadow_piano`, `blind_pick`, `blind_pick_balls`, `bulb_tightening`, `can_empty_select`, `grasp_classify`, `hardness_classify`, `insert_hdmi`, `insert_hole`, `insert_tube`, `lift_bottle`, `lift_can`, `pull_out_key`, `put_bottle_in_shelf`, `tactile_memory_match`, `tension_strap`, `weight_classify`, `wipe_vase`.

### 2. OpenRouter Server (optional)

```bash
./.venv/bin/python3 TouchMem/serving/openrouter_server.py --key-file .openrouterkey --port 8110
```

## Configuration Variants

Standard tasks provide up to 6 configs (3 modes × 2 APIs), plus `*_non_privileged*.yaml` for SAM3-based perception:

| # | Mode | API | Config Pattern |
|---|---|---|---|
| 1 | Single-turn | Tactile | `openvitac_<task>.yaml` |
| 2 | Multi-turn | Tactile | `openvitac_<task>_multiturn.yaml` |
| 3 | Multi-turn + VDM | Tactile | `openvitac_<task>_multiturn_vdm.yaml` |
| 4 | Single-turn | Motion | `openvitac_<task>_no_tactile.yaml` |
| 5 | Multi-turn | Motion | `openvitac_<task>_no_tactile_multiturn.yaml` |
| 6 | Multi-turn + VDM | Motion | `openvitac_<task>_multiturn_vdm_no_tactile.yaml` |

**VDM (Visual Differencing Model)** compares before/after frames using a separate multimodal VLM specified via `--visual-differencing-model` (independent of the code-generation `--model`).

| Function Group | Tactile API | Motion API |
|---|---|---|
| `goto_pose`, `move_delta`, `open/close_gripper`, `rotate_gripper`, `get_object_pose`, `sample_grasp_pose`, `check_success` | Yes | Yes |
| `get_tactile_data`, `detect_slip` | Yes | No |

## Running Evaluations

Example using `lift_can`:

```bash
MODEL="openrouter/deepseek/deepseek-v4-pro"
TASK=lift_can

# Single-turn + Tactile
./.venv/bin/python3 TouchMem/envs/launch.py \
    --config-path env_configs/openvitac/$TASK/openvitac_${TASK}.yaml \
    --model "$MODEL" --total-trials 10

# Multi-turn + Tactile
./.venv/bin/python3 TouchMem/envs/launch.py \
    --config-path env_configs/openvitac/$TASK/openvitac_${TASK}_multiturn.yaml \
    --model "$MODEL" --total-trials 10

# Multi-turn + VDM + Tactile
./.venv/bin/python3 TouchMem/envs/launch.py \
    --config-path env_configs/openvitac/$TASK/openvitac_${TASK}_multiturn_vdm.yaml \
    --model "$MODEL" \
    --visual-differencing-model "openrouter/qwen/qwen3-235b-a22b" \
    --total-trials 10

# Motion-only ablation (no tactile)
./.venv/bin/python3 TouchMem/envs/launch.py \
    --config-path env_configs/openvitac/$TASK/openvitac_${TASK}_no_tactile.yaml \
    --model "$MODEL" --total-trials 10
```

### Batch Execution

```bash
bash scripts/run_all_openvitac.sh "openrouter/deepseek/deepseek-v4-pro" 10 0
```

## Outputs

Results are written to `outputs/<model>/openvitac_<task>/`:

```
trial_01_sandboxrc_0_reward_1.000_taskcompleted_1/
├── code.py                 # LLM-generated code
├── summary.txt             # Execution log
├── video_combined.mp4      # Episode recording
└── prompts_and_responses/  # Prompt/response history
```

A trial succeeds when `reward=1.000` and `taskcompleted=1`:

```bash
cd outputs/<model>/openvitac_<task>/
echo "$(ls -d trial_*_taskcompleted_1 2>/dev/null | wc -l) / $(ls -d trial_* 2>/dev/null | wc -l)"
```

## Recommended Models & Baselines

| Model | CLI Identifier |
|---|---|
| DeepSeek R1 | `openrouter/deepseek/deepseek-r1` |
| DeepSeek V3 | `openrouter/deepseek/deepseek-chat-v3-0324` |
| DeepSeek V4 Pro | `openrouter/deepseek/deepseek-v4-pro` |

| Baseline Method | Success Rate |
|---|---|
| ACT (vision) | 30.9% |
| ACT + VITaL | 40.5% |
| ACT + OpenViTac | 48.0% |

## Troubleshooting

- **Server fails to start**: Check GPU availability with `nvidia-smi` and clear stale processes with `kill $(pgrep -f launch_openvitac)`.
- **Reset timeout**: The first `/reset` compiles cuRobo kernels and takes 1–2 minutes.
- **IK failures**: Avoid hand-computing quaternions; use `rotate_gripper()` and keep target `z > 0.05` m.
- **Object not found**: Prefix/substring matching applies (e.g., `"can"` matches `can_d4/d5/d6`, `"prism"` matches `prism*`).
- **403 ToS errors**: Some providers block robotics control prompts; use DeepSeek or a self-hosted vLLM endpoint.
