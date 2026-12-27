"""Serve or build the Microquack website.

The site root is frontend/. Hardware files keep the same URLs in preview and on Pages:

    /                       frontend/index.html
    /roadmap.html           frontend/roadmap.html
    /stl/...                hardware/stl/...
    /docs/wiring_diagram.svg hardware/wiring_diagram.svg
    /data/<hardware>.json   hardware/data/<hardware>.json

Usage, from the repo root (standard library only):
    python tools/site.py serve [--port 8742]   # preview at http://localhost:8742/
    python tools/site.py build [--out _site]   # write the folder GitHub Pages publishes

build also checks that every local link in the pages, the roadmap and the print manifest
points at a file with exactly that name; GitHub Pages is case-sensitive and Windows is not.
"""
import argparse
import functools
import http.server
import json
import os
import posixpath
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "frontend"
HARDWARE = ROOT / "hardware"
# URL path inside the site -> path in the repo.
MOUNTS = {
    "stl": HARDWARE / "stl",
    "docs/wiring_diagram.svg": HARDWARE / "wiring_diagram.svg",
    **{f"data/{name}.json": HARDWARE / "data" / f"{name}.json"
       for name in ("bom", "electronics", "harness", "motor_routes", "placement")},
}
SKIP = {"AGENTS.md"}  # notes for agents in frontend/, not part of the site
BASE = "/microquack/"  # where GitHub Pages serves the site; 404.html links from here


def resolve(url_path: str) -> Path:
    """Map a site URL path such as /stl/foot.stl to the file in the repo."""
    rel = posixpath.normpath("/" + unquote(url_path)).lstrip("/")  # no climbing out with ..
    rel = "" if rel == "." else rel
    for mount, target in MOUNTS.items():
        if rel == mount or rel.startswith(mount + "/"):
            return target / rel[len(mount):].lstrip("/")
    return SITE / rel


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        return str(resolve(urlsplit(path).path))

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def serve(port: int) -> None:
    handler = functools.partial(Handler, directory=str(SITE))
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as httpd:
        print(f"Serving the site at http://localhost:{port}/  (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


def exists_exact(path: Path, base: Path) -> bool:
    """True if the path exists under base with exactly this capitalisation."""
    rel = os.path.relpath(os.path.abspath(path), base)  # abspath keeps the case as written
    if rel.startswith(".."):
        return False
    folder = base
    for name in Path(rel).parts:
        if name not in os.listdir(folder):
            return False
        folder = folder / name
    return True


LINK = re.compile(r"""(?:href|src)\s*=\s*["']([^"']+)["']|url\(\s*["']?([^"')]+)["']?\s*\)""")


def local_links(out: Path):
    """Yield (source file, link target path) for every local link the site makes."""
    for page in list(out.rglob("*.html")) + list(out.rglob("*.css")):
        for match in LINK.finditer(page.read_text(encoding="utf-8")):
            link = match.group(1) or match.group(2)
            parts = urlsplit(link)
            if parts.scheme or link.startswith(("#", "//", "data:", "mailto:")):
                continue
            if not parts.path:
                continue
            path = unquote(parts.path)
            if path.startswith(BASE):
                yield page, out / path[len(BASE):]
            elif path.startswith("/"):
                yield page, Path(path)  # outside the site: reported as broken
            else:
                yield page, page.parent / path
    roadmap = json.loads((out / "data" / "roadmap.json").read_text(encoding="utf-8"))
    for stage in roadmap["stages"]:
        for tool in stage.get("tools", []):
            if not urlsplit(tool["url"]).scheme:
                yield out / "roadmap.html", out / urlsplit(tool["url"]).path
    manifest = json.loads((out / "stl" / "manifest.json").read_text(encoding="utf-8"))
    yield out / "stl" / "manifest.json", out / manifest["summary"]["print_plate"]
    for part in manifest["parts"]:
        for paths in (part.get("files") or {}).values():
            for path in [paths] if isinstance(paths, str) else paths:
                yield out / "stl" / "manifest.json", out / path
    test = out / "stl" / "test" / "manifest.json"
    data = json.loads(test.read_text(encoding="utf-8"))
    for path in [data["project"], *(piece["file"] for piece in data["pieces"])]:
        yield test, out / path


def build(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE, out, ignore=lambda folder, names: [n for n in names if n in SKIP])
    for mount, target in MOUNTS.items():
        dest = out / mount
        dest.parent.mkdir(parents=True, exist_ok=True)
        if target.is_dir():
            shutil.copytree(target, dest)
        else:
            shutil.copy2(target, dest)

    broken = sorted(
        {(src.relative_to(out).as_posix(), os.path.relpath(dst, out).replace(os.sep, "/"))
         for src, dst in local_links(out) if not exists_exact(dst, out)}
    )
    for src, dst in broken:
        print(f"broken link in {src}: {dst}", file=sys.stderr)
    if broken:
        raise SystemExit(f"{len(broken)} broken local link(s); fix them before publishing")
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) / 2**20
    print(f"Built {out} ({size:.0f} MB)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("serve", help="preview the site locally")
    s.add_argument("--port", type=int, default=8742)
    b = sub.add_parser("build", help="write the folder GitHub Pages publishes")
    b.add_argument("--out", type=Path, default=ROOT / "_site")
    args = parser.parse_args()
    if args.command == "serve":
        serve(args.port)
    else:
        build(args.out.resolve())


if __name__ == "__main__":
    main()
