"""Start the packaged app with its package imports and command-line options."""

import sys

from src.main import main

if __name__ == "__main__":
    raise SystemExit(main(demo="--demo" in sys.argv[1:]))
