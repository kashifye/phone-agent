#!/usr/bin/env python3
"""Back-compat shim: the entry point is `millie.py` now.

Everything that used to run `python tools/agent.py ...` - the docs, the notes in
FINDINGS.md, muscle memory - keeps working. There is one implementation, and it
lives in millie.py; this file only forwards to it so the app has a single name
without breaking the paths that mention the old one.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from millie import main  # noqa: E402

if __name__ == "__main__":
    main()
