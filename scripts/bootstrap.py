#!/usr/bin/env python3
"""
Bootstrap script — run once after clicking "Use this template" on GitHub.

Usage:
    python scripts/bootstrap.py
"""

import os
import re
import shutil
from pathlib import Path


def prompt(label: str, default: str = "") -> str:
    hint = f" [{default}]" if default else ""
    value = input(f"{label}{hint}: ").strip()
    return value or default


def replace_in_file(path: Path, replacements: dict[str, str]) -> None:
    try:
        text = path.read_text(encoding="utf-8")
        for old, new in replacements.items():
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")
    except (UnicodeDecodeError, IsADirectoryError):
        pass


def main() -> None:
    print("\n🚀  Python Project Blueprint — Bootstrap\n")

    tcg_pregrading = prompt("Project name (snake_case)", "my_project")
    project_title = prompt("Project title (human readable)", tcg_pregrading.replace("_", " ").title())
    description = prompt("Short description", "A Python project.")
    author = prompt("Your name", "NK")
    email = prompt("Your email", "ninadk1012@gmail.com")
    github_username = prompt("GitHub username", "ninadk10")
    repo_name = prompt("GitHub repo name", tcg_pregrading.replace("_", "-"))

    replacements = {
        "tcg_pregrading": tcg_pregrading,
        "tcg-pregrading": tcg_pregrading.replace("_", "-"),
        "TCG Pregrading": project_title,
        "A project to help pregrade trading cards.": description,
        "NK": author,
        "ninadk1012@gmail.com": email,
        "ninadk10": github_username,
        "tcg-pregrading": repo_name,
    }

    root = Path(__file__).parent.parent
    skip_dirs = {".git", ".venv", "venv", "__pycache__", "node_modules"}

    print("\n📝  Renaming files and updating content...")

    old_src = root / "src" / "tcg_pregrading"
    new_src = root / "src" / tcg_pregrading
    if old_src.exists() and tcg_pregrading != "tcg_pregrading":
        shutil.move(str(old_src), str(new_src))
        print(f"   Renamed src/tcg_pregrading/ → src/{tcg_pregrading}/")

    for path in root.rglob("*"):
        if any(part in skip_dirs for part in path.parts):
            continue
        if path.is_file():
            replace_in_file(path, replacements)

    print("\n✅  Done! Next steps:")
    print(f"   1. cd {repo_name}")
    print("   2. git init && git add . && git commit -m 'chore: initialise project'")
    print("   3. make install")
    print("   4. Start building 🎉\n")


if __name__ == "__main__":
    main()