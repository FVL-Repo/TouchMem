from TouchMem.envs.tasks.base import CodeExecutionEnvBase

PROMPT = """
You are controlling a Franka Emika robot with GelSight Mini tactile sensors
on both fingertips. The API is described below.

Goal: Grasp the can lying on its side and rotate it upright so it stands on
the table, then release it.

The robot is already beside the can — grasp directly without repositioning.

Write ONLY executable Python code (no code fences). Import numpy if needed.
"""

ORACLE_CODE = """
import numpy as np

close_gripper()
rotate_gripper("can", 1.5, steps=6)  # rotate in place, around can's axis
open_gripper()
if not check_success():
    close_gripper()
    rotate_gripper("can", 0.3, steps=2)
    open_gripper()

# Diagnostics
pos, quat, _ = get_object_pose("can")
tactile = get_tactile_data()
success = check_success()
print(f"Success: {success}")
print(f"Can pos: pos={pos}, quat_w={quat[0]:.3f}")
print(f"Tactile: L_contact={tactile['left_contact']} R_contact={tactile['right_contact']} "
      f"L_depth={tactile['left_depth_mm']:.2f}mm R_depth={tactile['right_depth_mm']:.2f}mm")
"""


class OpenViTacLiftCanCodeEnv(CodeExecutionEnvBase):
    prompt = PROMPT
    oracle_code = ORACLE_CODE


# --- The perception line ------------------------------------------------------
# Same scene, same primitives, same check; the pose read comes from SAM3 +
# depth instead of the simulator.  Two things are handed over differently, and
# both come from the first run on this line (2026-11-15, five seeds, 0/5).
#
# 1. The prompt says where the hand starts.
#
# The episode does not need a grasp pose, because pre_move leaves the hand AT
# the grasp: `grasp_actor(..., is_close=False)` drives the EE to the registered
# contact pose and stops there, so the fingers are open either side of the can
# when the program starts.  The shipped line -- "The robot is already beside
# the can -- grasp directly without repositioning" -- was read as "nearby": four
# of five seeds called sample_grasp_pose, treated the hand's own pose it returns
# on this line as a reference, rebuilt an EE target from the SAM3 centroid and
# moved the fingers 4-5 cm off the can before closing.  One of them sent the
# hand to z = -0.098, under the table.  All four closed on nothing.
#
# Rebuilding a grasp from the centroid cannot work here anyway.  Measured on
# seed 5 against the simulator: the can's origin was [0.723, -0.013, 0.026] and
# the centroid came back [0.687, 0.054, 0.033] -- 7.7 cm out, on a can 4-6 cm
# across.  The centroid is a fine answer to "roughly where is it"; it is not a
# grasp target.
#
# 2. depth-grip-scale is withheld.
#
# Its summary carries "a 20.5 target lands at 20.16-20.75", measured on
# grasp_classify against a rigid part.  All five seeds of the 2026-11-15 run
# passed exactly that number to close_gripper; this can's pads only reach
# 27.19 mm, so the close is judged a failure and raises, ending the episode.  It
# is the one seed that kept the existing grasp (open, close, nothing else) that
# died this way.  The number that fits this object is the sim's own
# TaskCfg.adaptive_grasp_depth_threshold = 27.75, which close_gripper already
# defaults to when no threshold is given.
PERCEPTION_PROMPT = """
You are controlling a Franka Emika robot with GelSight Mini tactile sensors
on both fingertips. The API is described below.

Goal: Grasp the can lying on its side and rotate it upright so it stands on
the table, then release it.

The episode opens with the fingers already at the grasp: open, either side of
the can. Closing the gripper is the grasp — any motion before that carries the
fingers off the can.

Write ONLY executable Python code (no code fences). Import numpy if needed.
"""


class OpenViTacLiftCanPerceptionCodeEnv(OpenViTacLiftCanCodeEnv):
    """The can on the perception line (``OpenViTacPerceptionApi``)."""

    prompt = PERCEPTION_PROMPT

    # The `manipulate` routing this task gets by default, minus depth-grip-scale.
    # Named one by one because the library has no per-skill exclusion knob --
    # only whole families, and that skill's family is `sense`, which this task
    # needs for every other reading it is given.
    tactile_skills = (
        "cruise-height",
        "descent-until-contact",
        "grasp-pose-from-offset",
        "one-call-approach",
        "orientation-fix-high",
        "preserve-existing-grasp",
        "reflex-stop-on-events",
        "regrasp-after-slip",
        "small-step-insertion",
        "descend-until-supported",
        "keep-closed-if-task-allows",
        "lift-before-lateral",
        "seat-height-from-plate",
        "settle-after-release",
        "unload-before-open",
        "world-frame-transport",
        "channel-selection",
        "contact-flag-is-range",
        "differential-across-states",
        "shear-vs-displacement",
        "slip-pair-baseline",
        "tactile-cannot-locate",
    )
