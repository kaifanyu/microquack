"""Compatibility command for hardware/check_audio.py."""

from pathlib import Path
import runpy


if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[2] / "hardware/check_audio.py"), run_name="__main__")
