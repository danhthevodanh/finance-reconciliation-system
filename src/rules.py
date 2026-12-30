"""Load the payment rules and apply the withholding rule in one place."""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_rules(path: Path | None = None) -> dict:
    with open(path or ROOT / "config" / "payment_rules.toml", "rb") as f:
        return tomllib.load(f)


def pit_withheld(gross: int, rules: dict) -> int:
    """Tax to withhold from one commission payment, rounded to whole dong."""
    w = rules["withholding"]
    if gross < w["threshold_vnd"]:
        return 0
    return int(round(gross * w["rate"]))
