from TouchMem.envs.tasks.base import CodeExecutionEnvBase

PROMPT = """
You are controlling a Franka Emika robot with GelSight Mini tactile sensors
on both fingertips. The API is described below.

Goal: two upright cans stand side by side in front of the robot -- one fanta,
one pepsi. One of them is EMPTY and the other is full; that is the only way
they differ. Find the empty one by touch and put it in the basket.

Address the scene by name: "fanta_can", "pepsi_can" and "basket". Each can is
6.6 cm across and 12.2 cm tall, with its pose origin at its base; the fanta can
stands at x = 0.50, y = 0.02 and the pepsi can at x = 0.50, y = 0.20, each
within about a centimetre of that. The basket is a 16 cm square, 14.5 cm tall,
centred on x = 0.50, y = -0.20.

Which can is empty cannot be seen. They are the same size and the same
surface, so the gel is the only sensor that separates them, and no reading
tells you absolutely what an empty can feels like -- compare the two, taken
the same way in the same grip, and let the difference decide. The lift is part
of the reading: a can too heavy for the grip stays on the table while the hand
rises, so it did not come up -- that is an answer about the can, not a failed
attempt, and it is not a reason to squeeze harder.

Carry the empty can over the basket and release it with the can's own origin at
z = 0.172 -- its base about 2.5 cm above the rim, which is at 0.147. It has to
land inside the basket; the check reads the empty can's position in the
basket's own frame.

Write ONLY executable Python code (no code fences). Import numpy if needed.
"""

ORACLE_CODE = """
import time

# --- What decides this task ------------------------------------------------
# Two cans, one empty and one full, at fixed seats.  Both are the same size and
# the same surface, so nothing the API returns says "empty": the answer is how
# each one answers being picked up.  The reading is the pair comparison the
# library calls gel-shear-weight -- grasp both the same way while they still
# rest on the table, lift, and read the change in the two pads' shear
# difference.  A can carrying a load drags both gels one way; a light can
# barely shears them.
#
# The grip is the one grip-force-by-mass publishes for a can: 27.7.  At the
# 28.5 that suits a few-gram block a can slips out, and a can that slips reads
# ~0 shear -- exactly what a LIGHT can reads.  So the lift is checked as well
# as the gel: a can that stayed on the table is heavy whatever the shear says.
# That is why the two are compared and not scored one at a time.
#
# The 4.2 kg full can is far past what a 27.7 pinch holds, so in practice the
# lift alone often separates them; the shear is what decides when both come up.
CANS = ("fanta_can", "pepsi_can")
BASKET = "basket"

GRIP = 27.7            # the published can grip: holds a light can, not a full one
GRIP_FIRM = 26.5       # only if NEITHER can comes up at 27.7
LIFT_STEP = 0.01
LIFT_STEPS = 3
SETTLE_S = 0.4
HANG_SAMPLES = 3
FOLLOW_MIN = 0.015     # half the lift: below this the can stayed behind
CARRY_LIFT = 0.08      # clear the other can before any horizontal move
RELEASE_Z = 0.172      # the can's own origin: 2.5 cm above the basket rim


def median(vals):
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def measure(name, grip):
    \"\"\"Grasp the can while it rests, lift 3 cm, and report how it answered.\"\"\"
    pos, quat = sample_grasp_pose(name)
    goto_pose(pos, quat, z_approach=0.05)
    try:
        close_gripper(force_threshold=grip)
    except Exception as exc:
        # A close the object stops short of raises, and its numbers ride along
        # (the server reports the depth it landed on).  The fingers stay where
        # the can stopped them, so the grip below is still the real one -- let
        # the lift say whether it holds.
        print(f"{name}: close at {grip} reported {exc}")

    # Baseline: the can is still on the table, so nothing hangs from the gel
    # yet and any shear here is just the squeeze the close produced.
    base = get_tactile_data()
    rest_z = float(get_object_pose(name)[0][2])

    for _ in range(LIFT_STEPS):
        move_delta(dz=LIFT_STEP)
        time.sleep(SETTLE_S)

    hang_z = float(get_object_pose(name)[0][2])
    samples = []
    for _ in range(HANG_SAMPLES):
        samples.append(get_tactile_data())
        time.sleep(SETTLE_S)

    # The pads are mounted mirrored, so the load's common slide shows up with
    # opposite sign on the two of them.  The difference keeps the load and
    # cancels the squeeze.
    dl = median([s["left_marker_shear_dx"] - base["left_marker_shear_dx"]
                 for s in samples])
    dr = median([s["right_marker_shear_dx"] - base["right_marker_shear_dx"]
                 for s in samples])
    return {
        "grip": grip,
        "follow": hang_z - rest_z,
        "shear": abs(dl - dr),
        "left": dl,
        "right": dr,
    }


def lower_and_release(follow):
    \"\"\"Put the can back on the table, let go, and lift the hand clear.\"\"\"
    # The can is held rigidly, so lowering the hand by what the lift raised it
    # is what puts the can back on its own footprint.  A can that slipped has
    # nothing to lower.
    if follow > 0.005:
        move_delta(dz=-follow)
    open_gripper()
    move_delta(dz=0.06)


def report(measured):
    for name in CANS:
        print(f"{name}: follow={measured[name]['follow']:.3f} m "
              f"shear={measured[name]['shear']:.3f} px")


def decide(measured):
    \"\"\"Which can is the empty one, from the two measurements.\"\"\"
    lifted = [name for name in CANS if measured[name]["follow"] > FOLLOW_MIN]
    if len(lifted) == 1:
        # One came up and the other did not: the one that came up is empty.
        return lifted[0], "only one can came up with the hand"
    if len(lifted) == 2:
        # Both hang: the lighter one shears the gel less.
        return min(CANS, key=lambda n: measured[n]["shear"]), "both hang, lower shear"
    # Neither came up.  That is a grip too light for either can, not an answer
    # about them, so the caller re-measures instead of choosing.
    return None, "neither can came up"


measured = {name: measure(name, GRIP) for name in CANS}
for name in CANS:
    lower_and_release(measured[name]["follow"])
report(measured)

empty, why = decide(measured)
if empty is None:
    # Re-measure both at a firmer grip rather than trust a reading taken on a
    # can that never left the table.  Both are re-measured, so the comparison
    # stays like-for-like.
    measured = {name: measure(name, GRIP_FIRM) for name in CANS}
    for name in CANS:
        lower_and_release(measured[name]["follow"])
    report(measured)
    empty, why = decide(measured)
    print(f"Neither can came up at {GRIP}; re-measured at {GRIP_FIRM}")

if empty is None:
    # Still nothing lifts: fall back to the shear alone, which at least keeps
    # the choice deterministic instead of aborting the episode.
    empty = min(CANS, key=lambda n: measured[n]["shear"])
    why = "neither lifted at either grip, lower shear"

print(f"empty can: {empty} ({why})")

# --- Carry it over the basket and drop it in -------------------------------
pos, quat = sample_grasp_pose(empty)
goto_pose(pos, quat, z_approach=0.05)
close_gripper(force_threshold=measured[empty]["grip"])

# Lift clear of the other can before any horizontal travel: a resting can is
# pushed over, not carried.
move_delta(dz=CARRY_LIFT)


def move_by(dx=0.0, dy=0.0, dz=0.0):
    \"\"\"move_delta caps each axis at 0.10 m per call, so chunk long moves.\"\"\"
    for key, val in (("dx", dx), ("dy", dy), ("dz", dz)):
        while abs(val) > 0.002:
            step = max(-0.05, min(0.05, val))
            move_delta(**{key: step})
            val -= step


basket_pos, _, _ = get_object_pose(BASKET)
can_pos, _, _ = get_object_pose(empty)
# Horizontal first, then down: the can is well clear of the rim on the way over,
# and the drop height is the task's own BASKET_DROP_POSE.
move_by(dx=float(basket_pos[0]) - can_pos[0],
        dy=float(basket_pos[1]) - can_pos[1],
        dz=RELEASE_Z - can_pos[2])

# Back up 5 mm first, so the fingers are not still pressing on the can when
# they open -- the jaws drag what they are pressing.
move_delta(dz=0.005)
open_gripper()
# Physics only advances on motion, so the release needs a move to let the can
# fall the last 2.5 cm before the check reads where it landed.
move_delta(dz=0.04)
check_success()
"""


class OpenViTacCanEmptySelectCodeEnv(CodeExecutionEnvBase):
    prompt = PROMPT
    oracle_code = ORACLE_CODE
