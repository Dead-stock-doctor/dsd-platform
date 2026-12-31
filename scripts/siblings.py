"""Where the other Dead Stock Doctor repos are: clones next to dsd-platform (`make clone-all`).

DSD_<NAME>_DIR overrides one, e.g. DSD_INVENTORY_DIR=/src/dsd-inventory.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def repo(name: str) -> Path:
    """repo("dsd-inventory") -> the dsd-inventory clone. Fails clearly when it is missing."""
    env = "DSD_" + name.removeprefix("dsd-").upper().replace("-", "_") + "_DIR"
    path = Path(os.getenv(env) or ROOT.parent / name)
    if not (path / "app").is_dir():
        raise SystemExit(f"{name} is not at {path}: run `make clone-all` in dsd-platform, or set {env}")
    return path
