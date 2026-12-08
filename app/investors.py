"""Load the test investors stored in data/investors/."""
from pathlib import Path

from app.models import Profile

INVESTORS_DIR = Path(__file__).resolve().parent.parent / "data" / "investors"


def load_investor(name: str) -> Profile:
    """load_investor("a") reads data/investors/investor_a.json and validates it."""
    path = INVESTORS_DIR / f"investor_{name.lower()}.json"
    return Profile.model_validate_json(path.read_text(encoding="utf-8"))


def available_investors() -> list[str]:
    return sorted(p.stem.removeprefix("investor_") for p in INVESTORS_DIR.glob("investor_*.json"))