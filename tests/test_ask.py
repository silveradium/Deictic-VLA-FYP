"""The "This one?" check: what counts as a question (ask.py), and what Roxy then does (navila_node).

  python -m pytest tests/test_ask.py      numpy, opencv, requests and the NaVILA fork (NAVILA_DIR); no ROS, GPU or robot
"""

import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "ros_ws/src/navila_node")]
import fake_ros  # noqa: E402
from navila_node.ask import Target, decide, parse_answer, parse_target, vote  # noqa: E402

SIZE = [640, 480]


def at(name, bearing, conf=0.9, w=80, y=(200, 400), colours=()):
    x = 320 - 461.3 * math.tan(math.radians(bearing))
    return {"name": name, "conf": conf, "xyxy": [x - w / 2, y[0], x + w / 2, y[1]], "colours": colours}


@pytest.mark.parametrize("text, want", [
    ("Go to that chair and stop.", Target("chair")),
    ("go to that chair", Target("chair")),
    ("walk over to the chair please", Target("chair")),
    ("Go to that yellow bin and stop.", Target("trash bin", "yellow")),
    ("Go to the orange beam bag, turn left, go straight", Target("bean bag chair", "orange")),
    ("Go to that flower pot and stop.", Target("potted plant")),
    ("go there", Target(None)),
    ("Go over there and stop.", Target(None)),
    ("Go to there and stop.", Target(None)),
    ("go to that one", Target(None)),
    ("go to that", Target(None)),
    ("Go there, then turn left and go to the coffee table and stop.", Target(None)),
    ("Come here and stop.", None),
    ("turn left", None),
    ("Go forward and stop.", None),
    ("go to the chair on the left", None),
    ("go to the left chair", None),
    ("go towards the two chairs", None),
    ("Go to the person sitting down and stop.", None),
])
def test_parse_target(text, want):
    assert parse_target(text) == want


@pytest.mark.parametrize("text, want", [
    ("Yes.", True), ("yeah", True), ("Yes, that one.", True), ("Roxy, yes!", True), ("that's right", True),
    ("No.", False), ("no, the other one", False), ("not that one", False), ("nope", False),
    ("um", None), ("the right one", None), ("okay", True), ("", None),
    ("yes I think we should have dinner after the demo", None),
])
def test_parse_answer(text, want):
    assert parse_answer(text) is want


def test_named():
    chair = Target("chair")
    assert not decide(chair, [], SIZE).ask
    assert not decide(chair, [at("chair", 5)], SIZE).ask
    assert not decide(chair, [at("chair", 5), at("sofa", -10)], SIZE).ask
    assert not decide(chair, [at("chair", 5), at("chair", -20, conf=0.2)], SIZE).ask
    assert not decide(chair, [at("chair", 5), at("chair", 5.5, conf=0.6)], SIZE).ask  # one chair, boxed twice
    v = decide(chair, [at("chair", 25), at("chair", -4)], SIZE)
    assert v.ask and [round(b.bearing) for b in v.candidates] == [-4, 25]  # the nearest to straight ahead first


def test_colour():
    t = Target("trash bin", "yellow")
    yellow, blue = at("trash bin", 5, colours=["yellow"]), at("trash bin", -15, colours=["blue"])
    assert not decide(t, [yellow, blue], SIZE).ask
    assert decide(t, [yellow, at("trash bin", -15, colours=["yellow"])], SIZE).ask
    assert decide(t, [blue, at("trash bin", 9)], SIZE).ask  # none looks yellow: ask rather than guess


def test_there():
    there = Target(None)
    assert not decide(there, [at("chair", 2)], SIZE).ask
    assert decide(there, [at("chair", 2), at("chair", -15)], SIZE).ask
    assert not decide(there, [at("chair", 2), at("sofa", -20)], SIZE).ask
    assert decide(there, [at("chair", 2), at("trash bin", -7)], SIZE).ask
    person = {"name": "person", "conf": 0.9, "xyxy": [300, 50, 400, 470]}
    worn = {"name": "bag", "conf": 0.8, "xyxy": [320, 200, 380, 280]}
    assert not decide(there, [person, worn, at("chair", 2, w=60, y=(300, 400))], SIZE).ask


def test_own_head_is_not_an_object():
    head = {"name": "chair", "conf": 0.9, "xyxy": [150, 400, 440, 480]}
    assert not decide(Target("chair"), [head, at("chair", 3)], SIZE).ask


def test_vote():
    ask, clear = (decide(Target("chair"), b, SIZE) for b in ([at("chair", 9), at("chair", -9)], [at("chair", 9)]))
    assert vote([ask, clear, ask]).ask and not vote([clear, ask, clear]).ask


# ---------------- the robot ----------------
pytestmark_node = pytest.mark.skipif(fake_ros.NAVILA is None, reason="no NaVILA fork (NAVILA_DIR)")
CHAIRS = (-85.0, -110.0)  # degrees in the room; the policy turns to -90


def room(*yaws):
    def detect(world, rgb, classes):
        assert "chair" in classes
        return {"size": SIZE, "boxes": [at("chair", b) for y in yaws if abs(b := y - world.degrees) < 34]}
    return detect


def start(policy, detect=None, text="Hey Roxy, go to that chair", **params):
    w = fake_ros.World(policy, detect or room(*CHAIRS), **params)
    w.run(0.2)
    w.hear(text)
    return w


def asked(w, n=1, seconds=15):
    assert w.run(seconds, lambda: w.paws() == n and w.mode == "ask_listen"), (w.mode, w.paws())


@pytestmark_node
def test_two_chairs_yes():
    w = start([[3, 3, 3, 3], [3, 3, 1, 1], [1, 1, 0]])
    asked(w)
    assert w.path == ["turn"] and abs(w.degrees - CHAIRS[0]) < 5  # faces the nearer one, has not walked
    assert w.said() == ["This one?"]
    w.run(1)
    w.hear("Yes.")
    w.run(1)
    assert w.x == w.y == 0 and w.mode == "ask_listen"  # the paw is still up
    assert w.run(15, lambda: w.mode == "done")
    assert len(w.requests) == 3 and w.requests[2][0] is None  # a new picture, the same episode
    assert w.paws() == 1 and math.hypot(w.x, w.y) > 0.4
    assert w.sent("navila/instruction") == ["go to that chair"]  # "Yes." never became a request


@pytestmark_node
def test_no_then_yes():
    w = start([[3] * 4, [3, 3, 1, 1], [1, 0]])
    asked(w)
    w.run(4)
    w.hear("No.")
    asked(w, 2)
    assert abs(w.degrees - CHAIRS[1]) < 5
    w.run(4)
    w.hear("yeah")
    assert w.run(15, lambda: w.mode == "done") and math.hypot(w.x, w.y) > 0.2


@pytestmark_node
@pytest.mark.parametrize("answers", [["No.", "No."], []])
def test_gives_up_facing_the_person(answers):
    w = start([[3] * 4, [3, 3, 1, 1], [3] * 4])
    for n, a in enumerate(answers or [None], 1):
        asked(w, n)
        w.run(4)
        if a:
            w.hear(a)
    assert w.run(25, lambda: w.mode == "done")
    assert abs(w.degrees) < 5 and w.x == w.y == 0 and w.said()[-1] == "Okay, show me again."
    w.hear("Hey Roxy, go to that chair")  # and works again
    assert w.run(2, lambda: w.mode == "executing") and w.requests[-1][0] is not None  # a new episode


@pytestmark_node
@pytest.mark.parametrize("text, yaws", [("Roxy, go to that chair", (-88,)), ("Roxy, go to that chair", ()),
                                        ("Roxy, come here", CHAIRS)])
def test_clear_walks_without_asking(text, yaws):
    w = start([[3] * 4, [3, 3, 1, 1], [0]], room(*yaws), text)
    assert w.run(20, lambda: w.mode == "done")
    assert w.paws() == 0 and w.said() == [] and math.hypot(w.x, w.y) > 0.4 and len(w.requests) == 3


@pytestmark_node
def test_reply_that_already_stopped():
    """After a STOP the StreamVLN server answers only STOP: a "yes" must still walk."""
    w = start([[3, 3, 3, 3], [3, 3, 1, 0]])
    asked(w)
    w.run(4)
    w.hear("yes")
    assert w.run(15, lambda: w.mode == "done")
    assert math.hypot(w.x, w.y) > 0.2 and len(w.requests) == 2


@pytestmark_node
def test_stop_while_asking():
    w = start([[3] * 4, [3, 3, 1, 1]])
    asked(w)
    w.hear("stop")
    yaw = w.degrees
    w.run(20)
    assert w.mode == "done" and w.degrees == yaw and w.x == 0 and w.said() == ["This one?"]
    assert w.sent("navila/asking")[-1] is False


@pytestmark_node
def test_no_detector_walks():
    def broken(*a):
        raise ConnectionError("no route")
    w = start([[3] * 4, [3, 3, 1, 1], [0]], broken)
    assert w.run(20, lambda: w.mode == "done") and w.paws() == 0 and math.hypot(w.x, w.y) > 0.4


@pytestmark_node
def test_off_is_the_old_behaviour():
    w = start([[3] * 4, [3, 3, 1, 1], [0]], ask=False)
    assert w.run(20, lambda: w.mode == "done") and w.paws() == 0 and math.hypot(w.x, w.y) > 0.4


@pytestmark_node
def test_listening_time_starts_after_roxys_own_voice():
    w = start([[3] * 4, [3, 3, 1, 1], [0]])
    asked(w)
    w.mute(True)
    w.run(12)
    w.mute(False)
    w.run(8)
    assert w.mode == "ask_listen"
    w.type("yes")  # the dashboard's text box
    assert w.run(1, lambda: w.mode != "ask_listen")
    assert w.sent("stt/request") == ["go to that chair"]


@pytestmark_node
def test_dry_run_moves_nothing():
    w = start([[3] * 4, [3, 3, 1, 1], [0]], room(0, 20), enable_motion=False)
    assert w.run(40, lambda: w.mode == "ask_listen")
    assert w.paws() == 0 and w.path == [] and w.said() == ["This one?"]
