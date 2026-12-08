<h1 align="center">TouchMem</h1>
<h3 align="center">Improving Embodied Coding Agents with Tactile Memory</h3>

<p align="center">
  <strong>A Code-as-Policies framework that enables VLM-based robotic coding agents to
  <em>acquire</em>, <em>remember</em>, and <em>reuse</em> tactile manipulation skills.</strong>
</p>

<p align="center">
  <a href="https://flyingc2004.github.io/TouchMem/"><img src="https://img.shields.io/badge/Project-Website-2458b3?style=for-the-badge" alt="Project website"></a>
  <a href="https://arxiv.org/abs/2612.01109"><img src="https://img.shields.io/badge/arXiv-2612.01109-2458b3?style=for-the-badge&logo=arxiv" alt="arXiv paper"></a>
  <a href="https://github.com/FVL-Repo/TouchMem"><img src="https://img.shields.io/badge/GitHub-Code-202a3b?style=for-the-badge&logo=github" alt="GitHub code"></a>
  <a href="#quick-start"><img src="https://img.shields.io/badge/Get-Started-2458b3?style=for-the-badge" alt="Get started"></a>
</p>

<p align="center">
  <a href="#overview">Overview</a> &nbsp;|&nbsp;
  <a href="#repository-map">Repository Map</a> &nbsp;|&nbsp;
  <a href="#installation">Installation</a> &nbsp;|&nbsp;
  <a href="#quick-start">Quick Start</a> &nbsp;|&nbsp;
  <a href="#documentation">Documentation</a> &nbsp;|&nbsp;
  <a href="#citation">Citation</a>
</p>

<p align="center">
  <a href="docs/media/touchmem_architecture.png"><img src="docs/media/touchmem_architecture.png" alt="TouchMem Architecture" width="100%"/></a>
</p>

---

## Overview

Existing embodied coding agents rely primarily on vision and raw execution logs, struggling in contact-rich manipulation where high-dimensional touch signals are hard to parse in code and naive log reuse misleads generation when object properties shift.

**TouchMem** closes the tactile loop through three modules:

| Module | Operation | Mechanism |
|---|---|---|
| **Tactile Representation** | **Acquire** | Converts raw optical tactile inputs (RGB, depth, marker flow) into a compact 7D physical feature vector per fingertip: **Normal Contact** (contact flag, depth), **Marker Motion** (displacement magnitude, directional coherence, 2D shear vector), and **Surface Texture** (anisotropy, height roughness). |
| **Memory Compression** | **Remember** | Compresses multi-step interactions under a bounded context budget at two levels: episode-level **Contact-Event Records** (onset-to-release feature deltas) and a **Tactile Skill Library** of evidence-backed rules organized into `Sense`, `Act`, and `Place` families (`TouchMem/tactile_skills/`). |
| **Memory Retrieval** | **Reuse** | Combines turn-level **situation-key lookup** over contact records with **task-level skill routing**, verifying retrieved priors against live tactile features before reusing skills or adapting code. |

---

## Repository Map

```text
TouchMem/
├── TouchMem/
│   ├── integrations/tactile/  # Tactile, motion, perception, ball, and piano APIs
│   ├── serving/               # OpenViTac server, fast tactile reflex loop, video/action logs
│   ├── tactile_skills/        # 66 evidence-backed skills (sense/act/place), taxonomy, router
│   └── envs/                  # TouchMem launcher, trial runner, and 18 tactile task wrappers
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
- Python 3.10 and [uv](https://docs.astral.sh/uv/) (for `TouchMem`)
- Conda (for the `OpenViTac` simulation environment)
- CUDA 12.4-compatible PyTorch, NVIDIA Isaac Sim 4.5.0, Isaac Lab 2.1.1, cuRobo, and the bundled TacEx/UIPC packages inside `OpenViTac/third_party/TacEx`

### 1. Install `TouchMem`

```bash
git clone --recurse-submodules https://github.com/FVL-Repo/TouchMem.git
cd TouchMem

# Install uv if not present
curl -LsSf https://astral.sh/uv/install.sh | sh

uv python install 3.10 && uv venv -p 3.10
uv sync
```

### 2. Install `OpenViTac` (Simulation Backend)

Clone `OpenViTac` as a sibling directory (`TouchMem/../OpenViTac`), or set `OPENVITAC_ROOT` to its path, then run its automated installer:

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

---

## Quick Start

### 1. Launch Servers

```bash
# Terminal 1: OpenViTac simulation server (requires OpenViTac conda env)
conda activate OpenViTac
bash scripts/launch_openvitac_server.sh weight_classify 8120 0

# Terminal 2 (optional): OpenRouter LLM proxy
echo "sk-or-v1-your-key-here" > .openrouterkey
./.venv/bin/python3 TouchMem/serving/openrouter_server.py --key-file .openrouterkey --port 8110

# Terminal 3 (only for non-privileged SAM3 configs or interactive agent mode)
bash scripts/launch_sam3_server.sh 1 8114
```

### 2. Run TouchMem Evaluation

```bash
# Single task evaluation
./.venv/bin/python3 TouchMem/envs/launch.py \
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

---

## Citation

If TouchMem is useful for your research, please consider citing our work:

```bibtex
@misc{li2026touchmem,
  title         = {{TouchMem}: Improving Embodied Coding Agents with Tactile Memory},
  author        = {Jizhong Li and Mufan Shi and Nan Min and DaLi Zhou and
                   Shunlin Lu and Ziyi Ye and Zuxuan Wu and Yu-Gang Jiang},
  year          = {2026},
  eprint        = {2612.01109},
  archivePrefix = {arXiv},
  primaryClass  = {cs.RO},
  url           = {https://arxiv.org/abs/2612.01109}
}
```

---

Questions, reproducibility issues, or new task ideas? [Open an issue](https://github.com/FVL-Repo/TouchMem/issues).
