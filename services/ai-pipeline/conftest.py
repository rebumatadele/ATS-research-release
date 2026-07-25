"""Make the ai-pipeline packages importable when pytest runs from repo root
(the directory name contains a hyphen, so it cannot be a package prefix)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
