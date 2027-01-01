#!/usr/bin/env python3
"""Pack the skill into dist/cv-vault.skill, the one file that the Claude app takes.

    python3 tools/package_skill.py
"""
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "cv-vault"


def package(target: Path = REPO / "dist" / "cv-vault.skill") -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(SKILL.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.name != ".DS_Store":
                item = zipfile.ZipInfo(f"{SKILL.name}/{path.relative_to(SKILL).as_posix()}", (2027, 1, 1, 0, 0, 0))      # the same files give the same pack
                item.compress_type, item.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
                z.writestr(item, path.read_bytes())
        z.writestr(zipfile.ZipInfo(f"{SKILL.name}/LICENSE", (2027, 1, 1, 0, 0, 0)), (REPO / "LICENSE").read_bytes())
    return target


if __name__ == "__main__":
    made = package()
    with zipfile.ZipFile(made) as z:
        print(f"{made.relative_to(REPO)}: {len(z.namelist())} files, {made.stat().st_size / 1024:.0f} KB")
