"""The bearing sentence of the text methods. One template set for all three, so they differ only in
where the number comes from (configs/injection.yaml text:)."""

from __future__ import annotations

from data_pipeline.injection.geometry import wrap_deg


def sentence(bearing_deg: float, cfg: dict, kind: str = "pointing") -> str:
    """kind "pointing" (text_est, text_oracle) or "target_now" (text_oracle_odom). Left positive."""
    b = wrap_deg(bearing_deg)
    step = cfg["round_deg"]
    deg = int(round(abs(b) / step) * step)
    if abs(b) < cfg["straight_below_deg"] or deg == 0:
        return cfg[f"{kind}_straight"]
    if abs(b) >= cfg["behind_from_deg"]:
        return cfg[f"{kind}_behind"]
    return cfg[kind].format(deg=deg, side="left" if b > 0 else "right")


def with_sentence(instruction: str, extra: str) -> str:
    """The instruction with the sentence after it. NaVILA's normalize_instruction capitalises after
    '. ', so only the full stop between the two is added here."""
    base = instruction.strip()
    if base and base[-1] not in ".!?":
        base += "."
    return f"{base} {extra}" if base else extra
