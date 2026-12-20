"""Install the pinned CAD and engineering skills in this repository."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".agent-tools"
CONFIG = json.loads((ROOT / "agent/skills.json").read_text(encoding="utf-8"))


def checkout(key, ref):
    dest = CACHE / key / ref
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=dest.parent) as tmp:
            src = Path(tmp) / "source"
            subprocess.run(["git", "init", "-q", str(src)], check=True)
            subprocess.run(["git", "-C", str(src), "fetch", "--depth=1",
                            CONFIG[key]["repo"], ref], check=True)
            subprocess.run(["git", "-C", str(src), "checkout", "-q", "--detach", "FETCH_HEAD"], check=True)
            src.rename(dest)
    return dest


def bind_tool_paths(key, src, target):
    """Keep the bundled tools in the pinned checkout when installing a standalone skill."""
    if key not in ("cadsmith", "physical-engineering"):
        return
    path = target / "SKILL.md"
    text = path.read_text(encoding="utf-8")
    if key == "cadsmith":
        note = (f"Run CADSmith commands from `{src.relative_to(ROOT).as_posix()}` relative to "
                "the Microquack root. Resolve project input and output paths before changing directories.")
        text = text.replace("\n---\n", f"\n---\n\n{note}\n", 1)
    else:
        plugin = (src / CONFIG[key]["skills_dir"]).parent
        relative = Path(os.path.relpath(plugin, target)).as_posix()
        text = text.replace("../../references/", f"{relative}/references/")
        text = text.replace("the installed root, two directories above this skill directory",
                            f"the absolute path of `{plugin.relative_to(ROOT).as_posix()}` in Microquack")
    path.write_text(text, encoding="utf-8")


def install_skills(key, src):
    folder = src / CONFIG[key].get("skills_dir", "skills")
    for name in CONFIG[key]["skills"]:
        source = folder / name
        if not (source / "SKILL.md").is_file():
            raise SystemExit(f"Missing skill: {source}")
        for host in (".agents", ".claude"):
            target = ROOT / host / "skills" / name
            if target.exists():
                print("Keeping existing", target)
            else:
                shutil.copytree(source, target)
                bind_tool_paths(key, src, target)
                print("Installed", target)


def install(sim):
    for key, package in CONFIG.items():
        if "skills" not in package:
            continue
        install_skills(key, checkout(key, package["ref"]))
    if sim:
        env = ROOT / ".venv"
        if not env.exists():
            subprocess.run([sys.executable, "-m", "venv", str(env)], check=True)
        python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        deps = ["mujoco", "numpy", "onnxruntime", "zstandard", "pillow"]
        if shutil.which("uv"):
            subprocess.run(["uv", "pip", "install", "--python", str(python), *deps], check=True)
        else:
            subprocess.run([str(python), "-m", "pip", "install", *deps], check=True)
    print("Open a new agent session to load the skills.")


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim", action="store_true", help="also prepare the desktop simulator environment")
    install(parser.parse_args().sim)


if __name__ == "__main__":
    main()
