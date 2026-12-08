import sys

import pytest

from vn_tekla_mcp import tekla_api
from vn_tekla_mcp.tekla_api import TeklaError


def make_bin(root, version, runtime=False):
    bin_dir = root / version / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "Tekla.Structures.Model.dll").write_bytes(b"")
    target = bin_dir / "Net48Runtime" if runtime else bin_dir
    target.mkdir(exist_ok=True)
    (target / "Tekla.Structures.dll").write_bytes(b"")
    return bin_dir


def test_bin_detection_and_version(tmp_path):
    bin_dir = make_bin(tmp_path, "2024.0")
    assert tekla_api.is_tekla_bin(bin_dir)
    assert not tekla_api.is_tekla_bin(tmp_path)
    assert tekla_api.version_from_path(bin_dir) == "2024.0"


def test_dll_found_in_net48runtime(tmp_path):
    bin_dir = make_bin(tmp_path, "2025.0", runtime=True)
    assert tekla_api.is_tekla_bin(bin_dir)
    assert tekla_api.find_dll(bin_dir, "Tekla.Structures.dll").parent.name == "Net48Runtime"


def test_installed_bins_newest_first(tmp_path):
    make_bin(tmp_path, "2023.0")
    make_bin(tmp_path, "2025.0")
    found = tekla_api.installed_tekla_bins([tmp_path])
    assert [tekla_api.version_from_path(p) for p in found] == ["2025.0", "2023.0"]


def test_find_bin_prefers_env(tmp_path, monkeypatch):
    bin_dir = make_bin(tmp_path, "2024.0")
    monkeypatch.setenv("VN_TEKLA_MCP_BIN", str(bin_dir))
    env = tekla_api.find_tekla_bin()
    assert env["nguon"] == "VN_TEKLA_MCP_BIN" and env["phien_ban_thu_muc"] == "2024.0"


def test_find_bin_bad_env(tmp_path, monkeypatch):
    monkeypatch.setenv("VN_TEKLA_MCP_BIN", str(tmp_path))
    with pytest.raises(TeklaError) as err:
        tekla_api.find_tekla_bin()
    assert err.value.code == "bien_moi_truong_sai"


def test_find_bin_nothing_installed(monkeypatch, tmp_path):
    monkeypatch.delenv("VN_TEKLA_MCP_BIN", raising=False)
    monkeypatch.setattr(tekla_api, "running_tekla_bins", lambda: [])
    monkeypatch.setattr(tekla_api, "INSTALL_ROOTS", (tmp_path / "khong-co",))
    with pytest.raises(TeklaError) as err:
        tekla_api.find_tekla_bin()
    data = err.value.to_dict()
    assert data["loi"] == "khong_tim_thay_tekla" and "VN_TEKLA_MCP_BIN" in data["goi_y"]


def test_find_bin_two_running_versions(monkeypatch, tmp_path):
    monkeypatch.delenv("VN_TEKLA_MCP_BIN", raising=False)
    monkeypatch.setattr(tekla_api, "running_tekla_bins",
                        lambda: [make_bin(tmp_path, "2024.0"), make_bin(tmp_path, "2025.0")])
    with pytest.raises(TeklaError) as err:
        tekla_api.find_tekla_bin()
    assert err.value.code == "nhieu_phien_ban_tekla"


class FakeDotNetObject:
    """Mimics pythonnet: ref parameters come back as (return_value, ref_value)."""

    def __init__(self, values):
        self.values = values

    def GetReportProperty(self, name, placeholder):
        if name not in self.values:
            return (False, placeholder)
        return (True, type(placeholder)(self.values[name]))


def test_report_property_unwraps_ref_tuple():
    obj = FakeDotNetObject({"WEIGHT": 12.5, "ASSEMBLY_POS": "C1", "PHASE": 2})
    assert tekla_api._report(obj, "WEIGHT", "double") == 12.5
    assert tekla_api._report(obj, "ASSEMBLY_POS", "string") == "C1"
    assert tekla_api._report(obj, "PHASE", "int") == 2
    assert tekla_api._report(obj, "VOLUME", "double") is None


def test_report_property_survives_exceptions():
    class Broken:
        def GetReportProperty(self, name, placeholder):
            raise RuntimeError("COM")
    assert tekla_api._report(Broken(), "WEIGHT", "double") is None


def test_missing_pythonnet_gives_vietnamese_hint(monkeypatch, tmp_path):
    bin_dir = make_bin(tmp_path, "2024.0")
    monkeypatch.setenv("VN_TEKLA_MCP_BIN", str(bin_dir))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "pythonnet", None)  # import pythonnet -> ImportError
    backend = tekla_api.PythonnetTekla()
    with pytest.raises(TeklaError) as err:
        backend.status()
    assert err.value.code == "chua_cai_pythonnet"
    assert "pythonnet" in err.value.hint


def test_non_windows_is_reported(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(TeklaError) as err:
        tekla_api.PythonnetTekla().parts()
    assert err.value.code == "khong_phai_windows"
