from TouchMem.envs.tasks.base import CodeExecutionEnvBase

PROMPT = """
You are controlling a Franka Emika robot with GelSight Mini tactile sensors
on both fingertips. The API is described below.

Goal: the bottle is already in your grip, standing on the table. Carry it to
the shelf, put it into the bay and let go.

The scene holds a bottle and a shelf. The bottle stands at x = 0.50 with its
y drawn within 3 cm of 0.00. The shelf is a free-standing block standing on
the table; its origin is at y = 0.00 and x = 0.90, with x drawn up to 5 cm
either way from episode to episode. The bay is the opening in the shelf's
face; its centre sits at that same y, 20 cm short of the shelf's own x, and
21 cm above the shelf's own origin. A lip runs along the bay's mouth, so a
bottle carried upright will not pass it.

The check compares the bottle's own pose with that centre -- within 2 cm along
x, 2 cm along z and 10 cm along y -- and asks for the bottle's own axis within
15 degrees of vertical.

Write ONLY executable Python code (no code fences). Import numpy if needed.
"""

ORACLE_CODE = """
import numpy as np

# Lift up
move_delta(dz=0.18)

# Tilt back to clear shelf lip
move_delta(dry=-1.0)

# Rotate upright
for step in range(4):
    move_delta(dry=0.3)
    if detect_slip():
        close_gripper()

# Lower into bay
for step in range(10):
    move_delta(dz=-0.005)
    if detect_slip():
        break

open_gripper()
"""


class OpenViTacPutBottleInShelfCodeEnv(CodeExecutionEnvBase):
    prompt = PROMPT
    oracle_code = ORACLE_CODE
    # Delivery, not content: the same files the library routes to `manipulate`,
    # rendered in full.  No skill file was edited -- what changes is which ones
    # are handed over and how much of each.
    #
    # 1. The full rule, not the one-line form.  The compact render keeps the
    #    headline and drops the caveats, and on pull_out_key the caveat that
    #    saved the run sat in the body of depth-grip-scale.  This task has the
    #    mirror-image trap, so the same reasoning applies: the bottle is rigid,
    #    so a close asked for 20.5 lands at 20.16-20.75 mm and the task's early
    #    stop fires below 20 -- the caveat is the whole content of that skill
    #    here, not a footnote to it.
    #
    # 2. The set.  The library routes 21 skills here by type and by name; two
    #    of them are about getting the hand onto an object it is not yet
    #    holding (grasp-pose-from-offset, one-call-approach) and the bottle is
    #    already in the grip at reset, so both are dropped.  Everything else is
    #    the half of the library pull_out_key deliberately withheld: this is
    #    the first task that has to carry a held object, turn it high up,
    #    thread it past a lip, lower it until the support takes it, unload and
    #    only then open.  descent-until-contact stays: the bay is entered, and
    #    a pad leaving the far plane is the only collision signal on that leg.
    #    tactile-cannot-locate stays too, unlike on the key line -- the bottle
    #    and the shelf are both large enough for the segmenter, so "where did
    #    it end up" has an answer.
    tactile_skills = (
        "preserve-existing-grasp",
        "keep-closed-if-task-allows",
        "lift-before-lateral",
        "cruise-height",
        "world-frame-transport",
        "orientation-fix-high",
        "regrasp-after-slip",
        "small-step-insertion",
        "descent-until-contact",
        "descend-until-supported",
        "seat-height-from-plate",
        "unload-before-open",
        "settle-after-release",
        "depth-grip-scale",
        "contact-flag-is-range",
        "channel-selection",
        "differential-across-states",
        "shear-vs-displacement",
        "slip-pair-baseline",
        "reflex-stop-on-events",
        "tactile-cannot-locate",
    )
    tactile_skills_verbose = True
