import re
from pathlib import Path

from vn_tekla_mcp import cai_skill
from vn_tekla_mcp.server import mcp

import asyncio

SKILL = cai_skill.skill_source()
ROOT = Path(__file__).resolve().parents[1]


def test_skill_front_matter_and_dashes():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    match = re.match(r"^---\nname: (.+)\ndescription: (.+)\n---\n", text)
    assert match and match.group(1) == "thong-ke-tekla"
    assert "—" not in text and "–" not in text


def test_skill_mentions_only_real_tools():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    tools = {t.name for t in asyncio.run(mcp.list_tools())}
    mentioned = set(re.findall(r"`([a-z_]+)`", text)) & {n for n in re.findall(r"[a-z]+(?:_[a-z]+)+", text)}
    tool_like = {m for m in mentioned if m.startswith(("kiem_", "thong_", "dem_", "danh_", "cau_", "xuat_", "dat_"))}
    assert tool_like <= tools, tool_like - tools
    assert tools <= set(re.findall(r"`([a-z_]+)`", text))


def test_no_long_dashes_in_repo_text():
    for path in list(ROOT.glob("*.md")) + list((ROOT / "src").rglob("*.py")) + list((ROOT / "skills").rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        assert "—" not in text and "–" not in text, path


def test_install_skill_never_deletes_old_copy(tmp_path):
    dest = tmp_path / "skills" / "thong-ke-tekla"
    backups = tmp_path / "_backup"
    assert cai_skill.install_skill(dest, backups=backups).startswith("Đã cài")
    assert (dest / "SKILL.md").is_file()
    assert cai_skill.install_skill(dest, backups=backups).startswith("Đã có bản mới nhất")
    (dest / "SKILL.md").write_text("ban sua tay", encoding="utf-8")
    message = cai_skill.install_skill(dest, backups=backups)
    assert "bản cũ chuyển vào" in message
    moved = list(backups.iterdir())
    assert len(moved) == 1 and (moved[0] / "SKILL.md").read_text(encoding="utf-8") == "ban sua tay"
    assert (dest / "SKILL.md").read_text(encoding="utf-8") != "ban sua tay"


def test_cai_skill_cli_rejects_relative(capsys):
    assert cai_skill.main(["--dich", "tuong-doi"]) == 1
