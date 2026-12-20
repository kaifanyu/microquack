"""Compatibility command for hardware/make_bambu_plates.py."""

from pathlib import Path
import runpy


if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "hardware/make_bambu_plates.py"), run_name="__main__")
