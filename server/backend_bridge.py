"""The one place that imports the company's backend, from data/."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(DATA))

import backend  # noqa: E402

__all__ = ["backend", "DATA"]