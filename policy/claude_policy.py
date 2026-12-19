"""Compatibility entry point for agent/claude/claude_policy.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.claude.claude_policy import *  # noqa: E402, F403

if __name__ == "__main__":
    main()
