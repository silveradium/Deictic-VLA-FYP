"""Which one? Decides, after the opening turn, whether an instruction fits two or more objects in view.

Nothing here is trained: the boxes come from YOLO-World (scripts/yoloworld_server.py), an open-vocabulary detector
that takes the object's name as text. navila_node runs the check once per episode, before the first step forward,
and then raises a paw and asks "This one?" (docs/runbooks/ask-which-one.md).

  "Go to that chair"         two chairs anywhere in view                      -> ask
  "Go to that yellow bin"    two bins in view, and not exactly one is yellow  -> ask (colour: detector.py, from pixels)
  "Go there"                 the object nearest to straight ahead is the guess. Ask if there is another of the same
                             kind within same_gap degrees of it, or any other object within other_gap degrees.
                             (Two objects anywhere in view would be a question almost every time: rooms are full.)
  "Come here", "turn left", "go to the chair on the left"                     -> never asks

Pure Python, so tests/test_ask.py runs it without ROS.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

COLOURS = ["red", "orange", "yellow", "green", "blue", "purple", "pink", "brown", "black", "white", "grey"]
_COLOUR_ALIAS = {"gray": "grey", "silver": "grey", "violet": "purple", "oragne": "orange", "beige": "white",
                 "cream": "white"}

# What people say -> what YOLO-World is asked for. The wording matters: on the S2/S3 recordings "potted plant" finds
# 17 of 20 plants and "plant" none (conf 0.35)
NOUN_ALIAS = {
    "bin": "trash bin", "dustbin": "trash bin", "garbage bin": "trash bin", "rubbish bin": "trash bin",
    "trash can": "trash bin", "garbage can": "trash bin", "trash": "trash bin", "couch": "sofa", "settee": "sofa",
    "beam bag": "bean bag chair", "beanbag": "bean bag chair", "bean bag": "bean bag chair", "plant": "potted plant",
    "plant pot": "potted plant", "flower pot": "potted plant", "flowerpot": "potted plant", "pot": "potted plant",
    "flower": "potted plant", "houseplant": "potted plant", "office chair": "chair",
    "seat": "chair", "carton": "box", "cardboard box": "box", "shoes": "pair of shoes", "rucksack": "backpack",
}
# "Go there" names nothing: look for the things people point at. Not doors, shelves or screens: those are the room
PLACE_CLASSES = ["chair", "stool", "sofa", "bean bag chair", "coffee table", "potted plant", "vase", "trash bin", "bucket", "basket",
                 "box", "bag", "backpack", "suitcase", "helmet", "bottle", "book", "ball", "fan", "traffic cone"]
# Different names YOLO-World gives to one kind of thing
_KIND = {"stool": "chair", "bucket": "trash bin", "basket": "trash bin", "vase": "potted plant", "backpack": "bag",
         "suitcase": "bag"}
PERSON = "person"


def kind(name: str) -> str:
    return _KIND.get(name, name)



_GO = (r"\b(?:go|goto|walk|come|move|head|run|navigate|get)\b(?:\s+(?:over|straight|forwards?|up|back|ahead|on))*")
_THERE = re.compile(_GO + r"\s+(?:to\s+|towards?\s+)?(?:(?:right|just|over)\s+)*(?:there|that\s+way|that\s+one|"
                    r"this\s+one|that\s+(?:place|spot|thing|object)|that(?=\s*(?:$|[.,!?]|and\b|then\b)))", re.I)
_NAMED = re.compile(_GO + r"\s+(?:to|towards?)\s+(?P<det>that|the|this|a|an|those|these)\s+(?P<noun>[a-z][a-z' -]*)", re.I)
# The noun ends here
_NOUN_END = re.compile(r"\s+(?:and|then|please|over|there|now|for|stop)\b|[.,!?;]", re.I)
# The person already said which one, or means several
_RESOLVED = re.compile(r"\b(?:on|in|near|next|beside|behind|by|at|with|between|under|left|right|middle|first|second|last|"
                       r"nearest|closest|farthest|furthest|other|both|two|three|all)\b", re.I)
_NOT_OBJECTS = {"person", "man", "woman", "guy", "girl", "boy", "me", "him", "her", "left", "right", "wall", "floor",
                "corner", "middle", "center", "centre", "room", "end"}


@dataclass
class Target:
    noun: str | None  # what to ask the detector for; None: "there", any object
    colour: str | None = None

    def __str__(self):
        return " ".join(filter(None, (self.colour, self.noun))) or "there"

    def classes(self) -> list[str]:
        """The detector's vocabulary for this target. The other things are there to compete: asked for chairs alone,
        YOLO-World calls a sofa a chair."""
        if self.noun is None:
            return PLACE_CLASSES + [PERSON]
        return [self.noun] + [c for c in PLACE_CLASSES if c != self.noun and kind(c) != kind(self.noun)] + [PERSON]


def parse_target(text: str) -> Target | None:
    """The first thing the instruction sends Roxy to, or None when there is nothing to check."""
    there, named = _THERE.search(text), _NAMED.search(text)
    if there and (not named or there.start() <= named.start()):
        return Target(None)
    if not named:
        return None
    phrase = named.group("noun").lower()
    end = _NOUN_END.search(" " + phrase)
    phrase = (" " + phrase)[: end.start()].strip() if end else phrase.strip()
    if not phrase or _RESOLVED.search(phrase):
        return None
    colour, words = None, []
    for w in phrase.split():
        w = _COLOUR_ALIAS.get(w, w)
        if w in COLOURS and colour is None:
            colour = w
        else:
            words.append(w)
    noun = " ".join(words)
    if not noun or noun in ("one", "thing", "object", "place", "spot"):
        return Target(None)
    if _NOT_OBJECTS & set(words):
        return None
    noun = NOUN_ALIAS.get(noun, noun)
    if named.group("det").lower() in ("those", "these") and noun != "pair of shoes":
        return None  # "those chairs": several on purpose
    return Target(noun, colour)


@dataclass
class Box:
    name: str
    conf: float
    xyxy: tuple[float, float, float, float]
    bearing: float = 0.0  # degrees from straight ahead, left positive (as odometry's yaw)
    colours: tuple[str, ...] = ()  # what its pixels look like (detector.py)

    @property
    def area(self) -> float:
        x0, y0, x1, y1 = self.xyxy
        return max(0.0, x1 - x0) * max(0.0, y1 - y0)

    def inside(self, other: "Box") -> float:
        """How much of this box lies in the other one, 0..1."""
        a, b = self.xyxy, other.xyxy
        w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
        return max(0.0, w) * max(0.0, h) / self.area if self.area else 0.0


@dataclass
class AskConfig:
    conf: float = 0.35        # a box counts from here
    place_conf: float = 0.45  # the same for "go there", where every object in the room could be the one
    hfov_deg: float = 69.5    # the camera's horizontal field of view (Orbbec 640x480: fx 461)
    same_gap: float = 25.0    # "go there": another object of the same kind this close (degrees) is a question
    other_gap: float = 10.0   # "go there": any other object this close is a question
    min_area: float = 0.002   # smallest box, as a fraction of the picture
    dome_top: float = 0.70    # a box that starts below this height and runs off the bottom is Roxy's own head


@dataclass
class Verdict:
    ask: bool
    candidates: list[Box] = field(default_factory=list)  # the best guess first
    reason: str = ""


def bearing(x: float, width: int, hfov_deg: float) -> float:
    half = width / 2
    return math.degrees(math.atan((half - x) / half * math.tan(math.radians(hfov_deg / 2))))


def clean(raw: list[dict], size: tuple[int, int], cfg: AskConfig, conf: float | None = None) -> list[Box]:
    """Detector output -> one box per object, without Roxy's own head and specks. Best confidence first."""
    w, h = size
    out: list[Box] = []
    for d in sorted(raw, key=lambda d: -d["conf"]):
        b = Box(d["name"], d["conf"], tuple(d["xyxy"]), colours=tuple(d.get("colours", ())))
        b.bearing = bearing((b.xyxy[0] + b.xyxy[2]) / 2, w, cfg.hfov_deg)
        if b.conf < (conf or cfg.conf) or b.area < cfg.min_area * w * h or (
                b.xyxy[1] > cfg.dome_top * h and b.xyxy[3] > 0.97 * h):
            continue
        if b.name != PERSON and any(o.name != PERSON and max(b.inside(o), o.inside(b)) > 0.8 for o in out):
            continue  # the same object twice, or a part of it
        out.append(b)
    return out


def decide(target: Target, raw: list[dict], size: tuple[int, int], cfg: AskConfig | None = None) -> Verdict:
    cfg = cfg or AskConfig()
    boxes = clean(raw, size, cfg, cfg.conf if target.noun else cfg.place_conf)
    ahead = lambda b: abs(b.bearing)  # noqa: E731
    if target.noun is not None:
        found = sorted((b for b in boxes if b.name == target.noun), key=ahead)
        if target.colour:
            match = [b for b in found if target.colour in b.colours]
            if len(match) == 1:
                return Verdict(False, match, f"one {target}")
            found = match or found
        if len(found) >= 2:
            return Verdict(True, found, f"{len(found)} x {target}")
        return Verdict(False, found, f"one {target}" if found else f"no {target} seen")

    people = [b for b in boxes if b.name == PERSON]
    things = sorted((b for b in boxes if b.name != PERSON
                     and not any(b.inside(p) > 0.7 for p in people)), key=ahead)  # what someone holds or wears
    if not things:
        return Verdict(False, [], "nothing seen")
    best = things[0]
    rivals = [b for b in things[1:] if abs(b.bearing - best.bearing)
              <= (cfg.same_gap if kind(b.name) == kind(best.name) else cfg.other_gap)]
    if rivals:
        return Verdict(True, [best] + rivals, " / ".join(b.name for b in [best] + rivals))
    return Verdict(False, [best], f"one {best.name} ahead")


def vote(verdicts: list[Verdict]) -> Verdict:
    """Several pictures, one answer: the majority, so a single blurred frame decides nothing."""
    ask = sum(v.ask for v in verdicts) * 2 > len(verdicts)
    same = [v for v in verdicts if v.ask == ask]
    return same[-1]


# ---------------- the person's answer ----------------
_NO = re.compile(r"\b(?:no|nope|nah|not|wrong|other one|another one)\b", re.I)
_YES = re.compile(r"\b(?:yes|yeah|yep|yup|yea|correct|exactly|that's right|that is right|that's it|this one|that one|sure|"
                  r"go ahead)\b|^\W*(?:right|okay|ok)\W*$", re.I)
MAX_ANSWER_WORDS = 6  # longer is someone talking, not answering


def parse_answer(text: str) -> bool | None:
    """True yes, False no, None unclear (keep listening). "no" wins: "no, that one" is a no."""
    if len(re.findall(r"[a-z']+", text.lower())) > MAX_ANSWER_WORDS:
        return None
    if _NO.search(text):
        return False
    return True if _YES.search(text) else None
