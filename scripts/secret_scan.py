"""Convenience wrapper: `python scripts/secret_scan.py` (see voice_agent.secret_scan)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from voice_agent.secret_scan import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
