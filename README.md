<h1 align="center">TouchMem</h1>

<p align="center">
  <strong>TouchMem: Improving Embodied Coding Agents with Tactile Memory</strong><br/>
  A Code-as-Policies framework that enables VLM-based robotic coding agents to
  <em>acquire</em>, <em>remember</em>, and <em>reuse</em> tactile manipulation skills.
</p>

<p align="center">
  <img src="docs/media/touchmem_architecture.png" alt="TouchMem Architecture" width="100%"/>
</p>

---

## Overview

Existing embodied coding agents rely primarily on vision and raw execution logs, struggling in contact-rich manipulation where high-dimensional touch signals are hard to parse in code and naive log reuse misleads generation when object properties shift.

Built on [CaP-X](https://github.com/capgym/cap-x) and [OpenViTac](https://github.com/FVL-Repo/OpenViTac), **TouchMem** closes the tactile loop through three modules:

| Module | Operation | Mechanism |
|---|---|---|
| **Tactile Representation** | **Acquire** | Converts raw optical tactile inputs (RGB, depth, marker flow) into a compact 7D physical feature vector per fingertip: **Normal Contact** (contact flag, depth), **Marker Motion** (displacement magnitude, directional coherence, 2D shear vector), and **Surface Texture** (anisotropy, height roughness). |
| **Memory Compression** | **Remember** | Compresses multi-step interactions under a bounded context budget at two levels: episode-level **Contact-Event Records** (onset-to-release feature deltas) and a **Tactile Skill Library** of evidence-backed rules organized into `Sense`, `Act`, and `Place` families (`capx/tactile_skills/`). |
| **Memory Retrieval** | **Reuse** | Combines turn-level **situation-key lookup** over contact records with **task-level skill routing**, verifying retrieved priors against live tactile features before reusing skills or adapting code. |

---

## Repository Map

```text
cap-x/
├── capx/
│   ├── integrations/tactile/  # Tactile, motion, perception, ball, and piano APIs
│   ├── serving/               # OpenViTac server, fast tactile reflex loop, video/action logs
│   ├── tactile_skills/        # 66 evidence-backed skills (sense/act/place), taxonomy, router
│   └── envs/                  # CaP-X launcher, trial runner, and 18 tactile task wrappers
├── env_configs/openvitac/     # Task configs (single/multi-turn, VDM, no-tactile, non-privileged)
├── openvitac_skill/           # Interactive coding-agent surface (robo.py, SKILL.md, tools/)
├── scripts/                   # Server launchers, batch eval, skill ablations, video assembly
├── docs/                      # Architecture, API reference, eval guides, and figures
└── tests/                     # Unit and integration tests (tactile reflex, skills, perception)
```

---

## Installation

### Requirements

- Ubuntu Linux with an NVIDIA GPU and a compatible driver
- Python 3.10 and [uv](https://docs.astral.sh/uv/) (for `cap-x`)
- Conda (for the `OpenViTac` simulation environment)
- CUDA 12.4-compatible PyTorch, NVIDIA Isaac Sim 4.5.0, Isaac Lab 2.1.1, cuRobo, and the bundled TacEx/UIPC packages inside `OpenViTac/third_party/TacEx`

### 1. Install `cap-x` (TouchMem)

```bash
git clone --recurse-submodules https://github.com/FVL-Repo/TouchMem.git cap-x
cd cap-x

# Install uv if not present
curl -LsSf https://astral.sh/uv/install.sh | sh

uv python install 3.10 && uv venv -p 3.10
uv sync
```

### 2. Install `OpenViTac` (Simulation Backend)

Clone `OpenViTac` as a sibling directory (`cap-x/../OpenViTac`), or set `OPENVITAC_ROOT` to its path, then run its automated installer:

```bash
cd ..
git clone --branch tactile-memory-tasks https://github.com/Apiecehann/OpenTacBench.git OpenViTac
cd OpenViTac

# Make sure conda is initialized before running the installer.
conda activate base
bash scripts/install.sh
conda activate OpenViTac
```

The installer creates the `OpenViTac` conda environment with Isaac Sim, Isaac Lab, cuRobo, TacEx, and libuipc (do not replace the bundled TacEx/UIPC with the public release).

> Upstream CaP-X simulator extras (`robosuite`, `libero`, `b1k`, `verl`, `contactgraspnet`, `curobo`) remain supported; see [docs/libero-tasks.md](docs/libero-tasks.md), [docs/behavior-tasks.md](docs/behavior-tasks.md), and [docs/rl-training.md](docs/rl-training.md).

---

## Quick Start

### 1. Launch Servers

```bash
# Terminal 1: OpenViTac simulation server (requires OpenViTac conda env)
conda activate OpenViTac
bash scripts/launch_openvitac_server.sh weight_classify 8120 0

# Terminal 2 (optional): OpenRouter LLM proxy
echo "sk-or-v1-your-key-here" > .openrouterkey
./.venv/bin/python3 capx/serving/openrouter_server.py --key-file .openrouterkey --port 8110

# Terminal 3 (only for non-privileged SAM3 configs or interactive agent mode)
bash scripts/launch_sam3_server.sh 1 8114
```

### 2. Run TouchMem Evaluation

```bash
# Single task evaluation
./.venv/bin/python3 capx/envs/launch.py \
    --config-path env_configs/openvitac/weight_classify/openvitac_weight_classify.yaml \
    --model "openrouter/deepseek/deepseek-v4-pro" \
    --total-trials 10

# Batch evaluation across all 18 OpenViTac tasks
bash scripts/run_all_openvitac.sh "openrouter/deepseek/deepseek-v4-pro" 10 0

# Skill-family ablation runner (Sense / Act / Place)
bash scripts/run_skill_ablation.sh
```

### 3. Interactive Coding Agent Mode

To let an interactive coding agent (Claude Code, Codex, Cursor) control the robot directly via `openvitac_skill/robo.py` and `openvitac_skill/SKILL.md`, see [docs/openvitac_agent.md](docs/openvitac_agent.md).

### 4. Run Tests

```bash
./.venv/bin/pytest tests/integrations/test_tactile_skills.py tests/integrations/test_tactile_reflex.py -q
```

---

## Documentation

| Guide | Contents |
|---|---|
| [OpenViTac Tactile Eval](docs/running_openvitac_eval.md) | 18 tactile tasks, server setup, config variants, and batch evaluation |
| [OpenViTac API Reference](docs/openvitac_api_reference.md) | Tactile, motion, perception, and reflex API contracts & sensing recipes |
| [Tactile Skill Library](docs/openvitac_tactile_skill_library.md) | Design principles, `Sense`/`Act`/`Place` skill format, and task-level routing |
| [Tactile Reflex Architecture](docs/openvitac_tactile_reflex_architecture.md) | Two-loop hierarchical control (fast server reflex + slow LLM decision loop) |
| [Interactive Agent Guide](docs/openvitac_agent.md) | Driving OpenViTac from Claude Code / Codex / Cursor via `openvitac_skill/` |
| [Configuration](docs/configuration.md) | YAML format, CLI flags, and LLM provider setup |
| [Adding Environments](docs/adding-environments.md) | Creating simulators, task environments, and YAML configs |
| [Adding APIs](docs/adding-apis.md) | Implementing and registering new robot control APIs |
| [Development](docs/development.md) | Testing, linting, checkpoints, and troubleshooting |
| [Real-World Franka Bringup](docs/real-franka.md) | Real-robot setup with `robots_realtime` |
| [RL Training](docs/rl-training.md) | CaP-RL with GRPO/VeRL |

---

## Acknowledgement

TouchMem is built upon the [CaP-X](https://github.com/capgym/cap-x) coding-agent framework and the [OpenViTac](https://github.com/FVL-Repo/OpenViTac) / [UniVTAC](https://github.com/univtac/UniVTAC) visuo-tactile simulation platforms. We thank their authors for open-sourcing these foundations.

```bibtex
@article{fu2026capx,
  title   = {{CaP-X}: A Framework for Benchmarking and Improving Coding Agents for Robot Manipulation},
  author  = {Fu, Letian and Yu, Justin and El-Refai, Karim and Kou, Ethan and Xue, Haoru and Huang, Huang and Xiao, Wenli and Wang, Guanzhi and Niu, Dantong and Li, Fei-Fei and Shi, Guanya and Wu, Jiajun and Sastry, Shankar and Zhu, Yuke and Goldberg, Ken and Fan, Linxi},
  journal = {arXiv preprint arXiv:2603.22435},
  year    = {2026}
}

@article{wu2026openvitac,
  title   = {OpenViTac: Learning and Benchmarking Visuo-Tactile Policies in a Unified Sim-and-Real Framework},
  author  = {Wu, Yifan and Li, Qin and Min, Nan and Zhong, Guojin and Zhao, Haoyu and Li, Zhiyuan and Xu, Houze and Xu, Shengqi and Lin, Xingyao and Diao, Zijie and Liu, Zhaoxiang and Lian, Shiguo and Lu, Shunlin and Zhao, Shihao and Ye, Ziyi and Wu, Zuxuan and Jiang, Yu-Gang},
  journal = {arXiv preprint arXiv:2610.10384},
  year    = {2026}
}
```

## License

This project is released under the [MIT License](LICENSE).
