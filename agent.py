"""Entry point for cli-localagent V3.0 (compatible with agent.bat / ai.bat / python agent.py)."""

import sys

from localagent.agent import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
