#!/usr/bin/env python3
"""Validate integrity and seven-gate coverage of the release evidence catalog."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from packages.core.release_evidence import validate_release_evidence  # noqa: E402


def main() -> None:
    entries = validate_release_evidence(ROOT)
    gates = sorted({entry["gate"] for entry in entries})
    print(f"Validated {len(entries)} release evidence artifacts across gates {gates}.")


if __name__ == "__main__":
    main()
