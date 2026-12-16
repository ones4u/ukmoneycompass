#!/usr/bin/env python3
"""Build this site into dist/.

The builder itself lives in `_shared/build.py` so that it can stay identical
across the three site repositories. Running this file builds the site that
contains it:

    python3 build.py

Equivalent, without the wrapper:

    python3 _shared/build.py .
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

if __name__ == "__main__":
    sys.exit(
        subprocess.run(
            [sys.executable, str(ROOT / "_shared" / "build.py"), str(ROOT)],
            check=False,
        ).returncode
    )
