from capx.envs.tasks.base import CodeExecutionEnvBase

PROMPT = """
You are controlling a Franka Emika robot with GelSight Mini tactile sensors
on both fingertips. The API is described below.

Goal: the key is already in your grip, standing in its slot and turned away
from the slot's own heading. Turn it back in line and pull it straight out.

Address the scene by name: "key" and "slot". The slot is a block resting on
the table at x = 0.50, y = 0.00, and the key stands in it with its own origin
about 8 cm above the table. The pair is placed at a random heading each
episode, up to 45 degrees either way, and the key's own turn away from the
slot is drawn too -- between 45 and 90 degrees -- so neither angle carries
over from one episode to the next.

The slot is heavy and free-standing, not bolted down. The check compares it
with the heading it started at, so the turn has to be worked through the key:
lever against the block and the slot is what turns, not the key.

A keyed blade lifts only once it has come round to the slot's own heading;
while it is still crosswise it is the lip that has it, and no amount of pull
gets it past. The key's own turn away from the slot is always the same sense,
clockwise seen from above.

The check reads the key's own pose: its origin more than 9 cm above the table,
its own axis within 15 degrees of vertical, the hand still within 14 cm of it,
and the slot's heading unchanged.

Write ONLY executable Python code (no code fences). Import numpy if needed.
"""

ORACLE_CODE = """
import numpy as np

# --- What decides this task ------------------------------------------------
# The key is a blade in a keyed slot, already in the grip, turned 45-90 degrees
# away from the slot's own heading.  Three things have to hold at the end: the
# key's origin more than 9 cm up (it starts at 8.05), its axis within 15
# degrees of vertical, the slot's heading unchanged, and the hand still within
# 14 cm of the key -- so the blade has to come round to the slot's heading and
# then be lifted straight, and the slot must be loaded as little as possible
# on the way.
#
# Neither angle is fixed: the whole rig sits at a per-episode yaw of up to
# +-45 degrees and the key's own offset is drawn on top of it.  Both headings
# are poses the API returns, so the turn is measured rather than guessed, and
# the loop reads the key's yaw back after every step -- the key is what has to
# come round, not the hand.
#
# The sign of drz in the tool frame is not something the doc fixes, so the
# first step is spent finding it; a step the key does not follow means the
# blade is still caught on the lip or the grip has slipped, and the answer to
# both is a re-close rather than a harder twist.
def yaw_of(name):
    _, quat, _ = get_object_pose(name)
    w, x, y, z = quat
    return float(np.arctan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z)))


def wrap(angle):
    return (angle + np.pi) % (2.0 * np.pi) - np.pi


close_gripper()
detect_slip(threshold_px=2.0)      # first call only sets the reference

slot_yaw = yaw_of("slot")
sign = None
for _ in range(30):
    before = yaw_of("key")
    err = wrap(slot_yaw - before)
    if abs(err) < 0.05:
        break
    mag = min(0.15, max(0.02, abs(err)))
    direction = 1.0 if abs(err) < 1e-9 else np.sign(err)
    move_delta(drz=direction * mag if sign is None else sign * direction * mag,
               coord="ee")
    moved = wrap(yaw_of("key") - before)
    if abs(moved) < 0.01:
        print(f"key did not follow the turn ({moved:+.3f} rad): still caught "
              f"or slipped; re-closing")
        if detect_slip(threshold_px=2.0):
            close_gripper()
        continue
    if sign is None:
        sign = 1.0 if moved > 0 else -1.0

print(f"key yaw {np.degrees(yaw_of('key')):.1f} deg, "
      f"slot yaw {np.degrees(slot_yaw):.1f} deg")

# --- Pull it straight out --------------------------------------------------
# World-frame up: the key stands upright, so its own axis and world z agree.
# A pull the key does not follow is a blade still crosswise, not a weak hand.
for _ in range(8):
    z0 = float(get_object_pose("key")[0][2])
    if z0 > 0.10:
        break
    move_delta(dz=0.01)
    z1 = float(get_object_pose("key")[0][2])
    if z1 - z0 < 0.004:
        print(f"key stayed at z={z1:.3f} through a 1 cm pull")
        break

print(f"key ends at z={float(get_object_pose('key')[0][2]):.3f} m")
"""


class UniVTACPullOutKeyCodeEnv(CodeExecutionEnvBase):
    prompt = PROMPT
    oracle_code = ORACLE_CODE
    # Delivery, not content: the same files the library routes to `manipulate`,
    # handed over in full and cut to what this episode can use.
    #
    # Four things differ from the type routing this task gets by default.
    #
    # 1. The full rule, not the one-line form.  The compact render keeps the
    #    headline and drops the caveats, and both failures of the 2026-11-15
    #    non-privileged run were a headline whose caveat sat in the body:
    #    depth-grip-scale's summary advertises "a 20.5 target lands at
    #    20.16-20.75" and it was taken for a key that had bottomed out at 26.5,
    #    which the close rejects outright -- seeds 2 and 3 died on the first
    #    action that way.
    #
    # 2. The set.  The task starts with the key already gripped and never sets
    #    an object down, so the approach / search / transport / placing rules
    #    (cruise-height, descent-until-contact, grasp-pose-from-offset,
    #    one-call-approach, descend-until-supported, seat-height-from-plate,
    #    settle-after-release, unload-before-open, world-frame-transport) are
    #    about episodes this one does not run.  tactile-cannot-locate is left
    #    out too: it answers "where did it end up" with a pose read, and the
    #    key is not segmentable on this line.  no-absolute-without-reference is
    #    named directly -- it is typed for the classify family, and its rule
    #    (judge from a difference, never an absolute) is the only measurement
    #    available once the heading is gone.
    #
    # 3. stall-means-jam, which the type routing does not reach: it is typed
    #    `insert` and speaks of a part that stops sinking.  On this line the
    #    same rule is the whole of the turn: the blade stops following the
    #    hand when it reaches its heading, and the skill's response -- back
    #    off, retry, never add force -- is the only way past it.  Measured
    #    2026-11-15 on the non-privileged line: of five seeds, the four that
    #    turned and then kept turning past the stop all ended with the key
    #    still seated; the one that did not overshoot passed.
    #
    # 4. search-continues-after-miss, which is routed by explicit task name to
    #    blind_pick / blind_pick_balls and so is invisible here.  Its rule is
    #    the one that decides this task on the perception line: a refused
    #    motion costs one attempt, not the episode, and the try/except has to
    #    wrap the motion calls themselves.  Measured 2026-11-15 on the
    #    non-privileged line, after stall-means-jam was delivered: three of
    #    five seeds found the stop, and all three died on the refusal it
    #    raised -- the twist sat outside their try.  The one seed that caught
    #    it turned and lifted and passed.
    tactile_skills = (
        "stall-means-jam",
        "search-continues-after-miss",
        "preserve-existing-grasp",
        "keep-closed-if-task-allows",
        "orientation-fix-high",
        "regrasp-after-slip",
        "lift-before-lateral",
        "small-step-insertion",
        "channel-selection",
        "contact-flag-is-range",
        "depth-grip-scale",
        "differential-across-states",
        "shear-vs-displacement",
        "slip-pair-baseline",
        "no-absolute-without-reference",
    )
    tactile_skills_verbose = True


# --- The perception line ------------------------------------------------------
# On UniVTACPerceptionApi the pose read returns a centroid and NO orientation
# (the quaternion is a constant identity), so the closed loop above -- read the
# key's heading, read the slot's, subtract -- has nothing to close on: both
# headings come back 0 and the run declares itself aligned without turning.
#
# And the centroid does not rescue it.  Measured 2026-11-15 against the live
# scene: SAM3 scores "key" at 0.02 and returns some other part of the robot,
# while the slot block scores 0.92.  The key is a thin blade a few pixels
# across in a 480x270 head view and is not segmentable at that resolution, so
# nothing visual can say whether the key rose.
#
# What the scene does give is a mechanical stop.  Turned in 5-degree steps the
# key follows all the way and then, at the slot's own heading, seats in the
# keyway and refuses: measured on seeds 1-3, the last full step lands at
# -3.9 / -4.3 / -3.2 degrees of true error and the next call delivers under
# 1.5 of the 5 asked.  rotate_gripper reports exactly that as a refusal, so
# the stop is readable without any sensor at all.  Backing off 3 degrees un-
# loads it, and a 12 mm lift then carries the key on all three seeds.
#
# The gel still confirms the lift, because a refusal is also what a slipping
# grasp looks like: free, the pads barely stir (shear change under 1 px);
# held, they scrape up over the blade (25-48 px, coherence 0.08 to 0.61).
# Both matter -- the stop finds the heading, the gel says whether the key is
# really in hand.
ORACLE_CODE_PERCEPTION = """
import numpy as np

# --- What decides this task ------------------------------------------------
# The key is a blade in a keyed slot, already in the grip, turned 45-90
# degrees clockwise of the slot's heading.  It only comes out once it has come
# round to that heading, and the slot must not be turned on the way.
#
# Nothing here reports an angle: the pose read gives a constant identity
# quaternion and the key itself is too small for the segmenter to find, so the
# camera is no use at all.  The turn is answered by the world instead.  The
# blade turns freely until it comes round to the slot's heading, then seats in
# the keyway and refuses -- and a refusal is what rotate_gripper raises, so one
# exception is the whole measurement.  The seat sits a few degrees past the
# heading, so coming back off it by three degrees leaves the blade free.
#
# The pads then confirm the pull, because a refusal on the twist is also what a
# slipping grasp looks like.  Free, a 12 mm lift leaves the markers alone
# (shear change under 1 px); held, the pads scrape up over a key that stays put
# (25-48 px, coherence 0.08 -> 0.61).  It is a change across one lift, never an
# absolute: after a scrape the pads never return to the same resting shear.
STEP_RAD = np.deg2rad(5.0)
MAX_STEPS = 24          # 120 degrees commanded; the offset is at most 90
BACK_OFF_RAD = np.deg2rad(3.0)   # measured: one such back-off is resisted and
                                 # delivers about a degree, and that frees it
TEST_RISE_M = 0.012
SLIDE_PX = 6.0          # a shear change this big is the pads running over a
                        # key that stayed behind (measured: 25-48 px held,
                        # 0.4-1 px free)


def shear_px(reading):
    \"\"\"The larger pad's marker shear, in pixels.\"\"\"
    out = 0.0
    for side in ("left", "right"):
        if reading.get(side + "_contact", False):
            out = max(out, float(np.hypot(
                reading.get(side + "_marker_shear_dx", 0.0) or 0.0,
                reading.get(side + "_marker_shear_dy", 0.0) or 0.0)))
    return out


def is_stirred(reading, reference):
    \"\"\"True when this reading is a pad that has just run over the key.

    Only the shear change is trusted.  Coherence also rises when the pads
    scrape, but the TURN raises it too -- measured 0.90 during a plain twist
    on seed 1, with nothing sliding over anything -- so reading it as a scrape
    made a free lift look held and cost seed 3 of the first run.
    \"\"\"
    if reading.get("left_contact", False) is False:
        return True
    return abs(shear_px(reading) - shear_px(reference)) >= SLIDE_PX


def lift_test():
    \"\"\"Lift a centimetre: True when the key came with the hand.\"\"\"
    reference = get_tactile_data()
    reading = move_delta(dz=TEST_RISE_M, coord="world")
    if not is_stirred(reading, reference):
        return True
    print(f"  the pads ran over the key (shear {shear_px(reference):.1f} -> "
          f"{shear_px(reading):.1f} px, coherence to "
          f"{max(float(reading.get(s + '_marker_coherence', 0.0) or 0.0) for s in ('left', 'right')):.2f}"
          "): still held")
    move_delta(dz=-TEST_RISE_M, coord="world")
    return False


def twist(angle_rad):
    \"\"\"Turn the key: False when the world would not let it follow.\"\"\"
    try:
        rotate_gripper("key", float(angle_rad), steps=1)
        return True
    except Exception as exc:
        print(f"  the twist refused after {np.degrees(angle_rad):+.1f} deg was "
              f"asked: {str(exc)[:70]}")
        return False


# --- Turn until the blade seats -------------------------------------------
# This is the measurement: the blade runs free until the slot's own heading and
# then refuses.  Nothing else in this scene can be asked where the heading is.
seated_at = None
for step in range(MAX_STEPS):
    if not twist(STEP_RAD):
        seated_at = step + 1
        break
if seated_at is None:
    raise RuntimeError(
        f"the key never seated in {MAX_STEPS} twists of "
        f"{np.degrees(STEP_RAD):.0f} degrees: the blade never reached its heading")
print(f"the blade seated after {seated_at} twists "
      f"({np.degrees(seated_at * STEP_RAD):.0f} degrees commanded)")

# --- Come off the seat and lift -------------------------------------------
# The back-off is resisted too, and the refusal it raises is not a failure --
# measured on seeds 1-3, one 3-degree back-off delivers about a degree off the
# shoulder and that is already enough for the lift to carry the key.  So each
# back-off is followed by a lift whatever the twist said.  A lift that frees
# the key does not scrape the pads at all; only a lift into the shoulder does,
# which is why the loop stays short.
freed = False
for attempt in range(4):
    twist(-BACK_OFF_RAD)
    if lift_test():
        freed = True
        break

if not freed:
    raise RuntimeError(
        "the blade seated but never came free: four back-offs of "
        f"{np.degrees(BACK_OFF_RAD):.0f} degrees and every lift still scraped "
        "the pads. The lift is the only verdict left, so this run stops here.")

# --- Take it the rest of the way -------------------------------------------
# The successful lift already carried the key a centimetre, which is the pass
# line; two more take it clear of the lip and leave the check some margin.
for _ in range(3):
    move_delta(dz=0.01, coord="world")

check_success()
"""


class UniVTACPullOutKeyPerceptionCodeEnv(UniVTACPullOutKeyCodeEnv):
    """The key on the perception line (``UniVTACPerceptionApi``).

    Same scene, same primitives, same check, and — deliberately — the SAME
    PROMPT.  A prompt written for this line would have to name the way round
    the missing measurement, and that is exactly what a run on this line is
    supposed to find out: whether the skills carry an agent that is handed the
    task and the API contract and nothing else.  So the only things that differ
    are the API class in the config and the reference solution below, which
    exists to show the task is passable without the pose read.
    """

    oracle_code = ORACLE_CODE_PERCEPTION
