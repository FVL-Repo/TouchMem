# Tactile Skill Library: Design & Framework

A structured library of concise tactile decision rules ("what a gel reading means and how to act on it"), routed by task type and injected into LLM prompts (`TouchMem/tactile_skills/`).

> Distinct from `TouchMem/skills/` (which extracts Python functions from trajectories): this library stores **prompt-level decision rules**, not executable code.

---

## 1. Motivation & Audience Split

Previously, tactile knowledge was duplicated across task prompts, API docstrings, API reference docs, and `SKILL.md`, causing thresholds and validity conditions to drift. Splitting by **audience** resolves both duplication and scope:

| Location | Audience | Answers |
|---|---|---|
| **API docstring** | Eval LLM across all tasks | What a function does, parameter ranges, units, hard limits |
| **Task PROMPT** | Eval LLM on one task | What this task requires and its success criteria |
| **Tactile Skill Library** | Eval LLM on a task type | How to interpret readings, sequence actions, and recover |
| **History / Maintenance docs** | Maintainers | Provenance, falsified heuristics, and audit history |

---

## 2. Content Boundaries

Two quick tests determine where a rule belongs:
1. **"Does this hold even if no task exists?"** → Yes ⇒ **API docstring** (sensor physics, parameter semantics, server limits).
2. **"Does this tell the agent what action or decision to take?"** → Yes ⇒ **Skill library**.

**Meaning vs. usage**: The same number may appear in both places with different roles—e.g., `depth_mm` scale (`34` far plane / `28.3` gel surface / `20` firm) belongs in the docstring, while "take `min(L, R)`, never average" belongs in the skill library.

**Self-check for skill summaries**: *"If I delete this summary, what mistake will the LLM make?"* If there is no concrete answer, the summary is merely restating a definition.

**Falsified heuristics stay out of the library**: Every skill is routed into prompts; negative findings ("X didn't work") have no prompt target and belong only in `TouchMem/tactile_skills/HISTORY.md`.

---

## 3. Framework

### 3.1 Skill File Format

One skill per Markdown file at `TouchMem/tactile_skills/skills/<family>/<name>.md` (`name` must match the filename). Three families:
- **`sense`**: Extract a physical property or state from tactile readings.
- **`act`**: Trigger, terminate, or correct motions using tactile feedback.
- **`place`**: Set down an object and verify stable support.

YAML frontmatter fields:

| Field | Purpose |
|---|---|
| `id` / `name` / `family` | Unique identity (`id` is never reused after retirement) |
| `summary` | **The exact line injected into prompts**—one actionable rule with its threshold, no prose |
| `task_types` | Primary routing key (one or more types from `taxonomy.yaml`) |
| `tasks` / `not_tasks` | Optional task-level narrowing for object-calibrated thresholds |
| `channels` / `objects` | Tactile channels read and objects calibrated on |
| `evidence` | Empirical basis (`n` and measured ranges) |
| `copies` | Cross-references to any remaining external mentions |

Body sections (`## How`, `## Traps`) document rationale, threshold provenance, and failure modes; they are **not** included in compact prompt rendering.

### 3.2 Rendering

- `render_for_task(task, compact=True)` emits `- <name>: <summary>` (what the LLM actually receives).
- `compact=False` includes `evidence` and body text for human review.
- Always verify edits with `render_for_task("<task>")`—updating only body text does not change what the LLM sees.

### 3.3 Routing (`taxonomy.yaml`)

All 18 tasks map to 6 task types by the role tactile sensing plays:

| Task Type | Tactile Role | Tasks |
|---|---|---|
| `classify` | Reading is the answer | `weight_classify`, `hardness_classify`, `grasp_classify`, `tactile_memory_match`, `can_empty_select` |
| `insert` | Process feedback (contact, tilt, jam, seat) | `insert_hdmi`, `insert_hole`, `insert_tube` |
| `manipulate` | Grasp, search, and placement confirmation | `blind_pick`, `blind_pick_balls`, `lift_bottle`, `lift_can`, `pull_out_key`, `put_bottle_in_shelf` |
| `screw` | Thread direction, lead, and seating (`place` excluded) | `bulb_tightening` |
| `wipe` | Sustained contact pressure and sliding | `wipe_vase` |
| `force` | Target load held at a threshold | `tension_strap`, `arm_shadow_piano` |

- Routing delivers **all skills matching a task's type** (filtering by `tasks` / `not_tasks` only for object-specific numbers, e.g., cube vs. can hardness thresholds).
- **Single class-level override**: `OpenViTacBulbTighteningPerceptionCodeEnv` (`TouchMem/envs/tasks/tactile/openvitac_bulb_tightening.py`) overrides `tactile_skills` to omit `bulb-grasp-pose` (which relies on ground-truth grasp sampling). This invariant is locked by `test_the_only_hook_override_is_the_perception_bulb_variant`.

### 3.4 Module Layout (`TouchMem/tactile_skills/`)

| File | Responsibility |
|---|---|
| `taxonomy.yaml` | Task-to-type mapping (reconciled against `env_configs/openvitac/` by tests) |
| `library.py` | Loading, schema validation, routing, and compact/full rendering |
| `MAINTENANCE.md` | Checklist and gates for adding, merging, or retiring skills |
| `HISTORY.md` | Archive of falsified heuristics, consolidation rounds, and eval notes |

---

## 4. Design Principles

1. **Single source of truth**: Every rule lives in one place; other locations link rather than copy.
2. **Prompt budget discipline**: Every skill enters prompts, so every summary line must earn its tokens.
3. **Actionable rules only**: Phenomena without a decision rule are knowledge, not skills.
4. **Scoped numbers**: Every threshold states its calibration object and sample size (`n`) to prevent silent cross-object misuse.
5. **No falsified rules in the library**: Keep dead ends in `HISTORY.md`.
6. **Eval is the only content gate**: Structural tests verify schema and routing, not task performance—run evals before treating content edits as validated.
7. **Test routing against real configs**: Never rely solely on synthetic config stubs; resolve task names directly from actual `env_configs/openvitac/` files.

---

## 5. Current Status

- **66 skills** across 3 families: `sense` (30), `act` (28), `place` (8).
- **18 tasks** across 6 task types (`place` is excluded from `screw`).
- **Verification**:
  ```bash
  ./.venv/bin/pytest tests/integrations/test_tactile_skills.py -q
  ```
- Full historical audit and iteration log: `TouchMem/tactile_skills/HISTORY.md` and `TouchMem/tactile_skills/MAINTENANCE.md`.
