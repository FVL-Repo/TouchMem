# Hierarchical Tactile Control Architecture

Design specification for OpenViTac's **two-loop tactile control architecture**: a deterministic server-side **fast reflex loop** paired with a **slow LLM decision loop**. For the API contract, see [openvitac_api_reference.md](openvitac_api_reference.md) (§3.11–§3.12); for agent usage, see `openvitac_skill/SKILL.md`.

## 1. Motivation

Streaming raw tactile frames to an LLM fails for two reasons:
- **Representation gap**: Scalar summaries discarded directional shear (`mean_vec`) and provided no event semantics (slip, jam, seating).
- **Rate mismatch**: Tactile contact changes at simulation step frequency, whereas LLM calls are slow and expensive (~2 FPS render cost + context growth).

**Solution**: Handle contact termination deterministically inside the server's control loop using geometric marker features; reserve the LLM for decision-point reasoning over event digests and on-demand raw GelSight images.

## 2. Architecture Overview

```
LLM (Slow Loop, decision points) ──┬── move_reflexive(stop_on={...}) ──> event digest
                                   └── get_tactile_data() / get_tactile_image(side)
                                       (decision points only; never mid-motion)

Server (Fast Loop, ~0.5 s/step)  ── evaluates tactile events per sim step -> freezes arm on hit -> returns digest
```

- **Fast loop**: `move_reflexive` evaluates enabled stop conditions inside the motion loop, freezes the arm immediately on the first hit, and returns a structured digest—eliminating slow Python polling loops.
- **Slow loop**: Between motions, the agent inspects the digest, reads `get_tactile_data()`, and optionally saves/zooms raw marker grids via `get_tactile_image()`.

## 3. Event Vocabulary

Stop conditions are an OR combination of 7 events defined in [openvitac_api_reference.md](openvitac_api_reference.md) §3.11 with single-source defaults in `TouchMem/serving/tactile_reflex.py` (`DEFAULT_THRESHOLDS`):

- **Grounded thresholds**: `far_plane = 34.0 mm` and `light_grasp = 27.5 mm` come from `robot_cfg.py`; `shear_spike = 2.0 px` and `coherence = 0.7` match `detect_slip`. `mean_disp` uses per-marker L2 mean to match server `marker_displacement_px`.
- **Severity order** (breaks same-step ties for `terminated_by`): `hard_depth > slip > shear_spike > plateau > asymmetry > contact`.
- **Plateau contact guard**: `plateau` re-checks `depth < far_plane - 0.1` on every window step so free-space noise never triggers seating.
- **Signed direction**: `shear_dir_deg = atan2(dy, dx)` in the sensor UV frame distinguishes insertion drag from lateral jamming.

## 4. Key Implementation Mechanisms

1. **Dual-layer arm freeze**: Setting `_TASK.plan_success = False` alone does not stop `take_dense_action`, because `set_arm` teleports DOFs via `set_dof_positions(force=True)` before `_step`. On trigger, the reflex both sets `plan_success = False` and shadows `_TASK._robot_manager.set_arm` on the instance dict with a no-op (restored via `del instance.set_arm`).
2. **Per-step hook**: `_step` calls `self._step_callback(status_dict)`, so shadowing `_step_callback` on `_TASK.__dict__` (inside `try/finally`) intercepts every simulation step without modifying simulator source.
3. **Abort & retry semantics**: After a trigger, remaining loop iterations are no-ops and `delay(10)` is skipped. `plan_success` is restored unconditionally on exit so subsequent motions work. Planning retries restore `plan_success = True` between attempts, whereas a triggered reflex **never retries** at a smaller scale.
4. **FastAPI response models**: `MoveReflexiveResponse(ActionResponse)` explicitly declares `event` and `terminated_by`, and `TactileResponse` declares the 4 shear fields so Pydantic serialization preserves them.
5. **Render budget**: Each reflex step calls `_update_render()` (~2 FPS). Keep `move_reflexive` deltas `≤ 0.05 m` to stay well inside server/client timeouts.
6. **Marker reference**: `_MARKER_REFERENCE` captures a zero-contact clone of `marker[1]` on `/reset` (falling back to `marker[0]` if absent), matching `_sim_get_tactile_data`.
7. **Exception safety**: The step callback wraps all logic in `try/except`, latches errors into `ctx.error`, and turns subsequent steps into no-ops so `move()` never unwinds mid-trajectory.

## 5. Code Map

| File | Responsibility |
|---|---|
| `TouchMem/serving/tactile_reflex.py` | Pure-Python (no Isaac deps): `DEFAULT_THRESHOLDS`, `SideFeatures`, `extract_side_features`, stateful `TactileEventDetector`, `evaluate` |
| `TouchMem/serving/launch_openvitac_server.py` | Pydantic models, `_read_tactile_features`, `ReflexContext`, `_install_reflex` / `_uninstall_reflex`, `_sim_move_reflexive`, `/move_reflexive` |
| `TouchMem/integrations/tactile/openvitac_api.py` | Client `move_reflexive` and `get_tactile_image(side)` |
| `openvitac_skill/robo.py` | Re-exports `move_reflexive` and `get_tactile_image` for the interactive agent |
| `openvitac_skill/SKILL.md` | Agent guidance ("Two-loop control") |
| `tests/integrations/test_tactile_reflex.py` | Pure-CPU unit tests covering feature math, event boundaries, severity order, threshold overrides, and hook lifecycle |

## 6. v1 Scope & Non-Goals

- Not exposed in eval `functions()` (interactive agent surface only in v1).
- `_sim_move_reflexive` mirrors `_sim_move_delta` rather than refactoring it (kept in sync via comments).
- No mid-motion frame recording inside the step callback.
- Freeze relies on `set_arm` instance shadowing; re-verify if `take_dense_action` is refactored.

## 7. Verification

- **Unit tests (CPU, no sim)**:
  ```bash
  ./.venv/bin/pytest tests/integrations/test_tactile_reflex.py tests/integrations/test_openvitac_perception_semantics.py tests/integrations/test_skill_tools_zoom.py -q
  ```
- **Simulation checks** (verified on `insert_HDMI`): confirmed shear vector accuracy, early EE stop on `contact` and overridden `hard_depth`, clean `plan_success` recovery for subsequent `move_delta`, monitor-only mode (`stop_on=None`), single-atom action logging (no retries), and `:before`/`:after` video capture.
