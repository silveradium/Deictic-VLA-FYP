"""Geometry and text of the injection study on scenes with a known answer (no MediaPipe needed).

  python -m pytest tests/test_injection.py -q
"""

import math

import numpy as np
import pytest

from data_pipeline.injection import geometry as G
from data_pipeline.injection import text as T
from data_pipeline.injection.augment import oracle_bearings, signed_turn, text_for

K640 = G.Intrinsics(461.0, 461.0, 319.5, 239.5, 640, 480)
TEXT = {"round_deg": 5, "straight_below_deg": 5, "behind_from_deg": 175,
        "pointing": "The person is pointing about {deg} degrees to your {side}.",
        "pointing_straight": "The person is pointing straight ahead.",
        "pointing_behind": "The person is pointing behind you.",
        "target_now": "The target is now about {deg} degrees to your {side}.",
        "target_now_straight": "The target is now straight ahead.",
        "target_now_behind": "The target is now behind you."}


def test_square_crop_keeps_the_ray_through_each_pixel():
    K = K640.square_crop(512)
    p = np.array([0.4, -0.2, 3.0])
    u, v = K640.project(p)                      # pixel in the 640 x 480 frame
    s = 512 / 480
    assert np.allclose(K.project(p), [(u - 80) * s, v * s])


def test_mirrored_intrinsics_match_a_flipped_image():
    K = K640.square_crop(512)
    p = np.array([0.7, 0.1, 2.0])
    u, v = K.project(p)
    q = K.mirrored().project(p * [-1, 1, 1])     # the mirrored world, seen in the flipped image
    assert np.allclose(q, [511 - u, v])


def test_solve_translation_recovers_the_body_position():
    rng = np.random.default_rng(0)
    world = rng.normal(0, 0.4, (33, 3))
    t_true = np.array([-0.3, 0.25, 2.6])
    K = K640.square_crop(512)
    img = np.array([K.project(p + t_true) for p in world])
    t, err = G.solve_translation(img, world, np.ones(33), K)
    assert np.allclose(t, t_true, atol=1e-6) and err < 1e-6


def test_ray_floor_and_bearing():
    E = np.array([0.0, -0.9, 3.0])               # eye 0.9 m above the camera, 3 m ahead
    F = np.array([-0.4, -0.7, 2.8])              # fingertip towards the left, down, a little closer
    tgt, kind = G.ray_floor(F, F - E, 0.7, 5.0)
    assert kind == "floor" and tgt[1] == pytest.approx(0.7)
    assert G.bearing_deg(tgt) > 0                # left is positive
    assert G.bearing_deg(np.array([-1.0, 0.7, 1.0])) == pytest.approx(45)
    assert G.bearing_deg(np.array([0.0, 0.7, -2.0])) == pytest.approx(180)


def test_level_ray_goes_far_along_its_horizontal():
    tgt, kind = G.ray_floor(np.zeros(3), np.array([1.0, -0.5, -1.0]), 0.7, 5.0)  # up, right, towards camera
    assert kind == "level"
    assert G.bearing_deg(tgt) == pytest.approx(-135, abs=0.5)


def test_arms_picks_the_raised_straight_arm():
    w = np.zeros((33, 3))
    for side, sx in (("left", 0.2), ("right", -0.2)):
        w[G.SHOULDER[side]] = [sx, -0.5, 0]
        w[G.HIP[side]] = [sx * 0.6, 0, 0]
    w[G.ELBOW["left"]], w[G.WRIST["left"]] = [0.2, -0.2, 0], [0.2, 0.1, 0]        # hanging
    w[G.ELBOW["right"]], w[G.WRIST["right"]] = [-0.45, -0.5, 0], [-0.7, -0.5, 0]  # straight out
    a = G.arms(w, np.ones(33), 0.5, 120, 20)
    assert a[0].side == "right" and a[0].pointing and not a[1].pointing


def test_to_edge():
    assert np.allclose(G.to_edge([256, 256], [300, 256], 512, 512), [511, 256])
    assert np.allclose(G.to_edge([256, 256], [256, 200], 512, 512), [256, 0])


def test_circular_mean_wraps():
    assert abs(G.circular_mean_deg([170, -170])) == pytest.approx(180)


@pytest.mark.parametrize("deg,expect", [(0, "straight ahead"), (3, "straight ahead"), (42, "40 degrees to your left"),
                                        (-118, "120 degrees to your right"), (178, "behind you"),
                                        (-181, "behind you")])
def test_sentence(deg, expect):
    assert expect in T.sentence(deg, TEXT)


def test_with_sentence():
    assert T.with_sentence("Go there and stop", "X.") == "Go there and stop. X."
    assert T.with_sentence("Go there!", "X.") == "Go there! X."


def test_signed_turn():
    assert signed_turn("The next action is turn left 45 degree.") == 45
    assert signed_turn("The next action is turn right 15 degree.") == -15
    assert signed_turn("The next action is move forward 75 cm.") == 0


def test_oracle_flips_and_odometry_text_counts_down():
    report = {"per episode": [{"uid": "S_ep_1", "first turn deg": -90.0}]}
    o = oracle_bearings(report, ["S_ep_1", "S_ep_1_flip"])
    assert o == {"S_ep_1": -90.0, "S_ep_1_flip": 90.0}
    recs = [{"video_id": f"S_ep_1-{k}", "q": "Go there", "a": a, "frames": []} for k, a in enumerate([
        "The next action is turn right 45 degree.", "The next action is turn right 45 degree.",
        "The next action is move forward 75 cm.", "I think I should stop because I have finished the instruction."])]
    recs.append(dict(recs[-1]))  # the export repeats stop records
    analysis = {"S_ep_1": {"gesture (annotations)": True}}
    out, _ = text_for("text_oracle_odom", recs, analysis, o, {"text": TEXT})
    assert [r["q"].split(". ", 1)[1] for r in out] == [
        "The target is now about 90 degrees to your right.", "The target is now about 45 degrees to your right.",
        "The target is now straight ahead.", "The target is now straight ahead.", "The target is now straight ahead."]


def test_no_text_without_a_gesture():
    recs = [{"video_id": "S_ep_2-0", "q": "Go to the door", "a": "The next action is turn left 30 degree.", "frames": []}]
    out, stats = text_for("text_oracle", recs, {"S_ep_2": {"gesture (annotations)": False}}, {"S_ep_2": 30.0},
                          {"text": TEXT})
    assert out[0]["q"] == "Go to the door" and stats == {"records unchanged": 1}


def test_forearm_rule_picks_the_low_pointing_arm_over_a_relaxed_one():
    """A relaxed arm held 30 degrees off the torso (forearm hanging) against an arm pointing low."""
    w, vis = np.zeros((33, 3)), np.ones(33)
    for side, x in (("left", 0.2), ("right", -0.2)):
        w[G.SHOULDER[side]], w[G.HIP[side]] = [x, -0.5, 0], [x, 0, 0]
    w[G.ELBOW["left"]] = [0.2 + 0.3 * math.sin(math.radians(30)), -0.5 + 0.3 * math.cos(math.radians(30)), 0]
    w[G.WRIST["left"]] = w[G.ELBOW["left"]] + [0, 0.25, 0]
    w[G.ELBOW["right"]] = [-0.2 - 0.3 * math.sin(math.radians(25)), -0.5 + 0.3 * math.cos(math.radians(25)), 0]
    w[G.WRIST["right"]] = w[G.ELBOW["right"]] + [-0.2, 0.15, 0]
    assert G.arms(w, vis, 0.5, 90, 20)[0].side == "left"                   # the old rule: the wrong arm
    best = G.arms(w, vis, 0.5, 90, 35, by="forearm")
    assert best[0].side == "right" and best[0].pointing and not best[1].pointing
