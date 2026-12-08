"""Install the ``thong-ke-tekla`` skill for Claude Code.

``vn-tekla-mcp cai-skill`` copies the skill shipped with this package to
``~/.claude/skills/thong-ke-tekla``. An existing different copy is moved to
``Documents/vn-tekla-mcp/_backup`` first, never deleted.
"""

from __future__ import annotations

import argparse
import filecmp
import shutil
import sys
from datetime import datetime
from importlib import resources
from pathlib import Path

SKILL_NAME = "thong-ke-tekla"
_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def skill_source() -> Path:
    """Inside the wheel: vn_tekla_mcp/skills/...; from a source checkout: <repo>/skills/..."""
    packaged = Path(str(resources.files("vn_tekla_mcp") / "skills" / SKILL_NAME))
    if (packaged / "SKILL.md").is_file():
        return packaged
    return Path(__file__).resolve().parents[2] / "skills" / SKILL_NAME


def claude_dir() -> Path:
    return Path.home() / ".claude" / "skills" / SKILL_NAME


def backup_root() -> Path:
    return Path.home() / "Documents" / "vn-tekla-mcp" / "_backup"


def _same_tree(a: Path, b: Path) -> bool:
    cmp = filecmp.dircmp(a, b, ignore=["__pycache__"])
    if cmp.left_only or cmp.right_only or cmp.diff_files or cmp.funny_files:
        return False
    return all(_same_tree(a / sub, b / sub) for sub in cmp.common_dirs)


def install_skill(dest: Path, source: Path | None = None, backups: Path | None = None) -> str:
    """Copy the skill folder to ``dest``. Returns what happened, in Vietnamese."""
    source = source or skill_source()
    if not (source / "SKILL.md").is_file():
        raise OSError(f"Không thấy skill trong gói: {source}")
    note = ""
    if dest.exists():
        if dest.is_dir() and _same_tree(source, dest):
            return f"Đã có bản mới nhất: {dest}"
        backups = backups or backup_root()
        backups.mkdir(parents=True, exist_ok=True)
        moved = backups / f"{dest.name}_{datetime.now().strftime('%y%m%d-%H%M%S')}"
        shutil.move(str(dest), str(moved))
        note = f" (bản cũ chuyển vào {moved})"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, dest, ignore=_IGNORE)
    return f"Đã cài: {dest}{note}"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="vn-tekla-mcp cai-skill",
                                     description="Cài skill thong-ke-tekla cho Claude Code.")
    parser.add_argument("--dich", help="Thư mục đích tuyệt đối (mặc định ~/.claude/skills/thong-ke-tekla)")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        dest = Path(args.dich).expanduser() if args.dich else claude_dir()
        if not dest.is_absolute():
            raise ValueError("Thư mục đích phải là đường dẫn tuyệt đối.")
        print(install_skill(dest))
    except (OSError, ValueError) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1
    print("Khởi động lại Claude Code để nạp skill.")
    return 0
