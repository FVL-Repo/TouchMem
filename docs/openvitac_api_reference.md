# OpenViTac API Reference

Robot control and tactile sensing API backed by `TouchMem/serving/launch_openvitac_server.py`. All three API classes share the same simulation server and differ only in **exposed functions** and **pose source** (ground truth vs. camera perception).

> **Visibility rule**: LLMs in TouchMem eval only see and can call methods registered in `functions()`. Methods marked **agent-only** are bound directly by `openvitac_skill/robo.py` and are hidden from eval LLMs.

---

## 0. Execution Modes

| | Privileged | Non-Privileged | Interactive Agent (`robo`) |
|---|---|---|---|
| **API Class** | `OpenViTacTactileApi` | `OpenViTacPerceptionApi` | `OpenViTacPerceptionApi` |
| **`get_object_pose`** | Ground-truth prim origin + quaternion | SAM3 segmented point-cloud **centroid**, identity quat | Same as Non-Privileged |
| **Configs / Entry** | `*_multiturn*.yaml` | `*_non_privileged*.yaml` | `openvitac_skill/` |
| **Required Servers** | OpenViTac (8120) | OpenViTac (8120) + SAM3 (8114) | OpenViTac (8120) + SAM3 (8114) |

- `OpenViTacPerceptionApi` overrides only `get_object_pose`; motion, tactile, `sample_grasp_pose` (still ground-truth), and `check_success` are inherited.
- The interactive agent (`openvitac_skill/robo.py`) is permanently non-privileged with no ground-truth toggle.
- **Centroid vs. origin**: Non-privileged `position` is the segmented point-cloud centroid, whereas privileged `position` is the prim origin (often at the object base). Do not reuse privileged Z-offsets in non-privileged prompts.

### `/observation` Metric Camera Fields

`{cam}_rgb_base64` and `{cam}_depth_base64` are normalized display images. For metric 3D back-projection (`head` / `wrist`), use:

| Field | Description |
|---|---|
| `{cam}_depth_float32_base64` | Raw float32 depth (meters) base64-encoded; reshape to `{cam}_image_shape` `(H, W)` |
| `{cam}_intrinsics` | 3×3 camera intrinsic matrix (`fx`, `fy`, `cx`, `cy`) |
| `{cam}_cam_pos_w` | Camera world position `[x, y, z]` (m) |
| `{cam}_cam_quat_w_ros` | Camera world orientation `[w, x, y, z]` (ROS convention: +Z optical axis, cam → world) |

---

## 1. API Classes

| | `OpenViTacTactileApi` | `OpenViTacMotionApi` | `OpenViTacPerceptionApi` |
|---|---|---|---|
| **File** | `TouchMem/integrations/tactile/openvitac_api.py` | `openvitac_motion_api.py` | `openvitac_perception_api.py` |
| **Role** | Standard tactile + motion (privileged) | Motion-only ablation (no tactile) | Non-privileged SAM3 perception |
| **Motion return** | Tactile `dict` | `None` | Tactile `dict` (inherited) |
| **Gripper control** | Adaptive tactile force/position control | Position-only close; no `position`/`adaptive` args | Adaptive (inherited) |
| **`get_object_pose`** | Ground-truth prim pose | Ground-truth prim pose | SAM3 point-cloud centroid |

---

## 2. Function Overview

| Function | `TactileApi` | `MotionApi` | Eval LLM | Return |
|---|---|---|---|---|
| `goto_pose` | Yes | Yes | Yes | `dict` \| `None` |
| `move_delta` | Yes | Yes | Yes | `dict` \| `None` |
| `open_gripper` | Yes | Yes | Yes | `dict` \| `None` |
| `close_gripper` | Yes | Yes | Yes | `dict` \| `None` |
| `rotate_gripper` | Yes | Yes | Yes | `dict` \| `None` |
| `get_object_pose` | Yes | Yes | Yes | `(pos, quat, bbox\|None)` |
| `sample_grasp_pose` | Yes | Yes | Yes | `(pos, quat)` |
| `get_tactile_data` | Yes | No | Yes | `dict` |
| `detect_slip` | Yes | No | Yes | `bool` |
| `check_success` | Yes | Yes | Hidden in `TactileApi` | `bool` |
| `move_reflexive` | Yes | No | Agent-only | `dict` |
| `get_tactile_image` | Yes | No | Agent-only | `ndarray` \| `None` |
| `get_observation` / `get_ee_pose` | Yes | No | Agent-only | `dict` |

- `check_success` is hidden from `TactileApi` prompts (`_prompt_hidden`) and appended automatically by the eval harness. `MotionApi` exposes it directly.
- `move_reflexive`, `get_tactile_image`, `get_observation`, and `get_ee_pose` are agent-only.

### Core Tactile Classification Recipes

Always measure **weight before hardness/texture**—firm gripping destroys the light-grasp weight baseline.

| Property | Measurement | Threshold |
|---|---|---|
| **Weight** | Cross-finger shear difference between table baseline and lifted hold: `(L_hang - L_base) - (R_hang - R_base)` along `shear_dx` | Light `< 0.05 px`, heavy `0.7–1.0 px`; split at **`0.2 px`** |
| **Hardness** | `min(L, R)` depth drop between two non-adaptive closes (`position=0.10 -> 0.06`, `adaptive=False`) | Hard `~1.6 mm`, soft `~0.8 mm`; split at **`1.2 mm`** |
| **Texture** | Mean `marker_anisotropy` increase divided by `min(L, R)` depth drop between light (`27.5`) and firm (`20.5`) grasps | Rough `0.10–0.13 /mm`, smooth `0.01–0.03 /mm`; split at **`0.06 /mm`** |

---

## 3. Function Reference

### 3.1 `goto_pose`

```python
goto_pose(position: ndarray, quaternion_wxyz: ndarray, z_approach: float = 0.0) -> dict | None
```

Moves the **end-effector** (not the grasped object) to the target pose. Use `z_approach=0.05–0.10` for top-down pick/place approaches and `0.0` for free-space motion.

- **Object offset**: To place a held object at target `T`, command `T + (grasp_pos - object_pos)`; commanding `T` directly drives the object into the table and fails planning.
- **Single-call grasp approach**: Reach the grasp pose in one `goto_pose` call. Splitting into intermediate waypoints introduces ~1 mm error that drags the object laterally on close.
- **Prefer `move_delta` for carrying**: `goto_pose` re-commands wrist orientation, which can twist a lightly grasped object on contact.
- Returns tactile `dict` (`None` in `MotionApi`); raises `RuntimeError` on planning failure.

---

### 3.2 `move_delta`

```python
move_delta(dx=0.0, dy=0.0, dz=0.0, drx=0.0, dry=0.0, drz=0.0, coord="world") -> dict | None
```

Primary primitive for contact-rich motion (insertion, alignment, carrying).

- **Per-step limits**: Translation `≤ 0.10 m` per axis, rotation `≤ 0.5 rad` (~30°); target `Z ≥ 0.01 m`.
- **Minimum step**: Every axis below `2 mm` / `0.02 rad` raises `RuntimeError` (no-op rejection). Closed-loop descent cannot converge finer than 2 mm per step.
- **Rotation frame**: `coord="world"` rotates around the robot base origin (swinging the EE along a ~2 cm arc for 0.04 rad). Use `coord="ee"` for in-place small rotations, or `rotate_gripper` for large rotations.

```python
# Stop-on-range descent (TactileApi only)
while True:
    fb = move_delta(dz=-0.005)
    if fb["left_contact"] or fb["right_contact"]:
        break  # Note: contact fires ~5.6 mm before physical gel touch (§3.9)
```

---

### 3.3 `open_gripper`

```python
open_gripper() -> dict | None
```

Fully opens the gripper and returns post-open tactile feedback (`None` in `MotionApi`).

- **Placement discipline**: Only release once the object is supported (its Z stops decreasing during small ~5 mm steps). Retract ~5 mm before opening to unload finger pressure; opening while pressing wedges or tips the object, while opening >1 cm above drops it.
- **Task check**: Some tasks (e.g., `weight_classify`) do not require releasing—keep holding after reaching the pad if `check_success` only checks object pose.

---

### 3.4 `close_gripper`

```python
close_gripper(force_threshold: float | None = None,
              position: float | None = None,
              adaptive: bool = True) -> dict | None
```

`TactileApi` closes adaptively using gel depth feedback; `MotionApi` closes purely by position (takes no parameters, returns `None`).

- **`force_threshold`** (mm): Target gel depth. Smaller depth = firmer grip: `34` = far plane (no surface), `~28.3` = undeformed gel surface, `~27.7–28.5` = light grasp, `~20` = firm press. `None` uses the task default (~25.5 mm).
- **`position`** (`0.0` closed to `1.0` open): Target finger opening fraction. When both `position` and `force_threshold` are given, whichever triggers first stops the close.
- **`adaptive`**: `True` (default) uses depth servoing; `False` commands finger position directly. **Must be `False`** when measuring object compliance/hardness via two positions.
- **Realized vs. requested depth**: Actual depth can drift by several tenths of a millimeter; always read back `min(left_depth_mm, right_depth_mm)`.

**Key sensing notes:**

- **Hardness**: Use `close_gripper(position=0.10, adaptive=False)` then `position=0.06, adaptive=False` and take the `min(L, R)` depth delta (hard ~1.6 mm vs. soft ~0.8 mm, threshold 1.2 mm). Never use `force_threshold` or `adaptive=True` on compliant objects—they yield until fingers bottom out, causing `Gripper action failed` or inverting the signal.
- **Weight**: Lightly grasp (`force_threshold=27.7`; `28.5` only holds very light objects <10 g and slips on ≥300 g cans), read baseline on table, lift ~3 cm in ~1 cm steps, read again, and compute `(L_hang - L_base) - (R_hang - R_base)` on `marker_shear_dx`. Verify the baseline is unloaded (`|L_base - R_base| ≤ 0.4 px`); if pre-loaded, re-open and re-approach in a single `goto_pose`. Do not use `marker_displacement_px` or `marker_coherence` for weight.
- **Carrying/placing delicate objects**: Translate with world-frame `move_delta` (lift ~3 cm first to avoid table drag) rather than `goto_pose`.

---

### 3.5 `rotate_gripper`

```python
rotate_gripper(object_name: str, angle_rad: float, steps: int = 4) -> dict | None
```

Rotates a held object in `steps` increments for large angles (`> 0.3 rad`). Verifies the object rotated at least 30% of the requested angle (min `0.05 rad`); raises `RuntimeError` if it slipped.

---

### 3.6 `get_object_pose`

```python
# Privileged
get_object_pose(object_name: str, return_bbox_extent: bool = False) -> tuple[ndarray, ndarray, ndarray | None]
# Non-privileged (OpenViTacPerceptionApi)
get_object_pose(object_name: str, return_bbox_extent: bool = False, camera: str = "head") -> ...
```

Matches by exact name → prefix/substring → task role name; ties break by proximity to workspace center. Always returns a 3-tuple `(position, quaternion_wxyz, bbox_extent)`:

- **`position`**: Prim world origin (privileged) or SAM3 point-cloud centroid (non-privileged), in meters.
- **`quaternion_wxyz`**: WXYZ quaternion (identity in non-privileged mode).
- **`bbox_extent`**: Full world-frame extents `[dx, dy, dz]` (not half-extents) when `return_bbox_extent=True`, else `None`. Raises `NotImplementedError` if unsupported.
- **Privileged placement height**: For bottom-origin prims, top surface Z is `pos[2] + bbox[2]` (do not divide by 2).
- **Non-privileged validation**: Rejects masks outside 30–10,000 valid depth points or dominated by points within 5 cm of the camera (arm self-occlusion); raises `RuntimeError` if both attempts fail.

---

### 3.7 `sample_grasp_pose`

```python
sample_grasp_pose(object_name: str) -> tuple[ndarray, ndarray]
```

Returns a ground-truth top-down grasp `(position, quaternion_wxyz)` for a simulator prim name (e.g., `"object_a"`, not a SAM3 phrase). Pair with `goto_pose(..., z_approach=0.05)`.

- **Anchor caveat**: The grasp offset is cached from the initial EE pose on the first call. It is only reliable for the initially anchored object; for other objects, reuse the measured `offset = grasp_pos - object_pos` from the first grasp.

---

### 3.8 `check_success`

```python
check_success() -> bool
```

Evaluates task completion. Hidden from LLM prompts in `TactileApi` (auto-invoked at script end); exposed directly in `MotionApi` and the interactive agent (which also sees numeric `detail` fields).

---

### 3.9 `get_tactile_data` (TactileApi only)

```python
get_tactile_data() -> dict
```

Reads both GelSight Mini sensors (`{side}` ∈ `{left, right}`). Every `TactileApi` motion call also returns these scalars, so a separate call is only needed for a stationary read.

| Key | Meaning |
|---|---|
| `{side}_contact` | `bool`: surface within sensor range (`depth < 33.9 mm`). Triggers ~5.6 mm **before** physical gel touch |
| `{side}_depth_mm` | Distance to nearest surface (mm). `34.0` = far plane, `~28.3` = undeformed gel surface, `< 28.3` = gel compressed, `~20` = firm press |
| `{side}_marker_displacement_px` | Mean absolute marker displacement since episode reset. Rises on any deformation; not a standalone slip signal |
| `{side}_marker_coherence` | Marker motion coherence (`0–1`). High = uniform shear/slip; low = compression or tracking loss |
| `{side}_marker_shear_dx` / `_dy` | Mean marker displacement vector (px, sensor UV frame). Preserves direction for weight and reflex events |
| `{side}_marker_anisotropy` | Row/column gradient ratio of marker image (`1.0` = isotropic; higher = directional texture). Computed client-side |

- **Confirming a real grasp**: Require `left_depth_mm < 28.3 and right_depth_mm < 28.3` **and** `max(left_marker_displacement_px, right_marker_displacement_px) > 1.0`. Empty-closing presses the two pads together (`27.8–29 mm`, both `contact=True`) with displacement `< 0.01 px`.
- **Texture classification**: Use the `marker_anisotropy` delta per mm of depth between light and firm grasps (§2). Do not use single-read `marker_coherence` (empirically non-discriminative).

---

### 3.10 `detect_slip` (TactileApi only)

```python
detect_slip(threshold_px: float = 2.0, coherence_threshold: float = 0.7) -> bool
```

Returns `True` if marker displacement increased by `> threshold_px` since the previous call with `coherence > coherence_threshold`.

- The first call establishes the reference and always returns `False`; call once before the monitored motion.
- Do not use `detect_slip` to detect table/support contact during placement—slow vertical pressing compresses rather than shears the gel. Track object Z with `get_object_pose()` instead.

---

### 3.11 `move_reflexive` (Agent-only)

```python
move_reflexive(dx=0, dy=0, dz=0, drx=0, dry=0, drz=0,
               coord="world", stop_on: dict | None = None) -> dict
```

Executes an incremental move (same limits as `move_delta`) while evaluating tactile stop conditions at **every simulation step** on the server. Freezes the arm immediately on the first triggered condition and returns an event digest. See [openvitac_tactile_reflex_architecture.md](openvitac_tactile_reflex_architecture.md) for architecture details.

**`stop_on` conditions** (OR-combined; omitted keys disabled; defaults from `TouchMem/serving/tactile_reflex.py:DEFAULT_THRESHOLDS`):

| Key | Default | Trigger Condition |
|---|---|---|
| `contact=True` | `34.0 mm` | Either finger sees a surface in range (`depth < 33.9 mm`) |
| `hard_depth=<mm>` | `20.0` | Either side `depth <= threshold` (over-press / jam protection) |
| `shear_spike=<px>` | `2.0` | Per-step displacement jump `>= threshold` with `coherence >= 0.7` |
| `slip=<deg>` | `30.0` | Adjacent-step shear angle rotation `>= threshold` (with `>= 2 px` norm, `coherence >= 0.7`) |
| `asymmetry=<mm>` | `3.0` | `\|L_depth - R_depth\| >= threshold` with at least one side in contact |
| `plateau={"mm": 0.5, "steps": 5}` | `0.5 mm / 5` | Depth flat within `mm` for `steps` consecutive contact steps (`depth <= 27.5 mm`) |
| `max_steps=<n>` | — | Safety cap after `n` evaluated steps |

**Return dict**: `tactile` (8-field dict), `terminated_by` (event name or `None` if completed), and `event` digest (`steps`, `max_shear_px`, `shear_dir_deg`, `asymmetry_mm`, `min_depth_mm`, `contact_step`, `events`, `callback_error`).

- Check `terminated_by` before assuming the full delta completed; a triggered stop is a valid outcome and is never retried.
- `stop_on=None` runs in monitor-only mode (full motion + digest).
- Each step triggers a full render (~2 FPS), so keep deltas `≤ 0.05 m`.

---

### 3.12 `get_tactile_image` (Agent-only)

```python
get_tactile_image(side: str = "left") -> np.ndarray | None
```

Returns the raw GelSight marker grid image `(H, W, 3)` `uint8` (~320×240) for `"left"` or `"right"`, or `None` if unavailable. Costs one full render (~0.5 s); call only at decision points, never mid-motion.

---

## 4. Error Handling & Timeouts

All HTTP errors are translated into actionable `RuntimeError` messages:

| Scenario | Error / Behavior |
|---|---|
| Planning failure | `Motion failed: <server message>` |
| Step too large | `Motion failed: \|dz\|=... exceeds per-step limit (0.100). Use multiple smaller steps instead.` |
| Step below minimum | `Motion failed: Delta is below the 2 mm / 0.02 rad minimum on every axis - the arm did NOT move.` |
| Target below table | `Motion failed: Target Z=... is below the table surface. Reduce the downward delta.` |
| Compliant object bottom-out | `Motion failed: Gripper action failed` (use `position` + `adaptive=False`) |
| Object slipped on rotate | `Motion failed: Object '...' rotated only ... (requested ...). ... re-grasp.` |
| Object not found | `Object '...' not found in scene` |
| Non-privileged perception failed | `Perception for '...' from camera '...' rejected on both attempts (...)` |
| POST timeout (600 s) | Probe `/health`: if alive, re-query state (action outcome unknown); if silent, server froze (watchdog SIGKILLs after 120 s and restarts) — treat trial as failed |
| GET timeout (40 s) | `Server did not respond within 30s for GET <path>` |
| Connection refused | `Cannot connect to simulation server at http://127.0.0.1:8120/...` — wait for `/health` |

Timeouts: `TactileApi` uses 600 s POST / 40 s GET (server watchdogs: 550 s / 30 s); `MotionApi` uses 150 s POST / 30 s GET.

---

## 5. Usage Examples (Privileged Context)

> Examples below assume privileged prim-origin poses. For non-privileged agent usage, see `openvitac_skill/SKILL.md`.

### 5.1 Tactile Grasp–Classify–Place (`OpenViTacTactileApi`)

```python
import numpy as np

def grasp_ok(fb):
    return (fb["left_depth_mm"] < 28.3 and fb["right_depth_mm"] < 28.3
            and max(fb["left_marker_displacement_px"],
                    fb["right_marker_displacement_px"]) > 1.0)

grasp_pos, grasp_quat = sample_grasp_pose("prism")
goto_pose(grasp_pos, grasp_quat, z_approach=0.05)

fb = close_gripper()
if not grasp_ok(fb):
    open_gripper()
    close_gripper(force_threshold=25.0)

# 1. Measure weight first (light grasp -> baseline -> lift 3 cm -> cross-finger shear diff)
close_gripper(force_threshold=27.7)
base = get_tactile_data()
for _ in range(3):
    move_delta(dz=0.01)
hang = get_tactile_data()
shear = ((hang["left_marker_shear_dx"]  - base["left_marker_shear_dx"])
       - (hang["right_marker_shear_dx"] - base["right_marker_shear_dx"]))
weight = "heavy" if abs(shear) > 0.2 else "light"

# 2. Measure texture after weight (anisotropy delta per mm of depth)
close_gripper(force_threshold=27.5); light = get_tactile_data()
close_gripper(force_threshold=20.5); firm  = get_tactile_data()
d_depth = (min(light["left_depth_mm"], light["right_depth_mm"])
           - min(firm["left_depth_mm"],  firm["right_depth_mm"]))
d_aniso = np.mean([firm[f"{s}_marker_anisotropy"] - light[f"{s}_marker_anisotropy"]
                   for s in ("left", "right")])
texture = "rough" if d_aniso / max(d_depth, 1e-6) > 0.06 else "plain"

# 3. Verify grasp, carry via world-frame move_delta, descend to pad top, release
p, _, _ = get_object_pose("prism")
if not grasp_ok(get_tactile_data()) or p[2] < 0.03:
    goto_pose(grasp_pos, grasp_quat, z_approach=0.05)
    close_gripper()
    p, _, _ = get_object_pose("prism")

pad_pos, _, pad_ext = get_object_pose(
    "orange_pad" if texture == "rough" else "green_pad", return_bbox_extent=True)
move_delta(dx=pad_pos[0] - p[0], dy=pad_pos[1] - p[1])
while True:
    p, _, _ = get_object_pose("prism")
    if p[2] - (pad_pos[2] + pad_ext[2]) <= 0.002:
        break
    move_delta(dz=-max(p[2] - pad_pos[2] - pad_ext[2], 0.002))

open_gripper()
move_delta(dz=0.08)
check_success()
```

### 5.2 Motion-Only Flow (`OpenViTacMotionApi`)

```python
import numpy as np

grasp_pos, grasp_quat = sample_grasp_pose("can")
goto_pose(grasp_pos, grasp_quat, z_approach=0.05)
close_gripper()
move_delta(dz=0.05); move_delta(dz=0.05)
rotate_gripper("can", np.pi / 2, steps=6)

can_pos, _, bbox = get_object_pose("can", return_bbox_extent=True)
table_z = can_pos[2] - bbox[2] / 2.0
lower_dist = can_pos[2] - max(bbox) / 2.0 - table_z - 0.001

move_delta(dz=-lower_dist)
open_gripper()
move_delta(dz=0.06)
check_success()
```
