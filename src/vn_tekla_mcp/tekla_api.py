"""Isolated access to Tekla Structures through the Tekla Open API (.NET) and pythonnet.

Everything that touches Tekla lives here. The rest of the package only sees plain Python
dicts, so tests replace the backend with ``tests/fake_tekla.py`` (``set_backend``) and never
need Tekla or pythonnet.

Open API names used below were checked on developer.tekla.com on 08/12/2026 (see README,
section "Nguồn tham khảo"). Points marked ``[Cần xác nhận lại]`` have not been run against a
real Tekla installation yet.

Units returned by Tekla: lengths in mm, VOLUME in mm3 (Tekla help: default unit of the
VOLUME template attribute), WEIGHT in kg [Cần xác nhận lại].
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable, Protocol

REQUIRED_DLLS = ("Tekla.Structures.dll", "Tekla.Structures.Model.dll")
OPTIONAL_DLLS = ("Tekla.Structures.Catalogs.dll", "Tekla.Structures.Datatype.dll")

# Candidate install roots. Tekla installs into "<root>\<version>\bin" (for example
# C:\Program Files\Tekla Structures\2024.0\bin). [Cần xác nhận lại] for every annual version.
INSTALL_ROOTS = (
    Path(r"C:\Program Files\Tekla Structures"),
    Path(r"D:\Program Files\Tekla Structures"),
    Path(r"C:\TeklaStructures"),
)

# Fields the write tool may change, mapped to the Part property that holds them.
WRITABLE_FIELDS = {"ten": "Name", "class": "Class", "finish": "Finish", "pha": "Phase"}


class TeklaError(Exception):
    """An error with a stable code and a Vietnamese message and hint."""

    def __init__(self, code: str, message: str, hint: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"loi": self.code, "thong_bao": self.message}
        if self.hint:
            data["goi_y"] = self.hint
        return data


class Backend(Protocol):
    """What the MCP server needs from Tekla. All values are plain Python types."""

    def status(self) -> dict[str, Any]: ...
    def parts(self) -> list[dict[str, Any]]: ...
    def assemblies(self) -> list[dict[str, Any]]: ...
    def selected(self) -> list[dict[str, Any]]: ...
    def phases(self) -> list[dict[str, Any]]: ...
    def profiles_exist(self, names: Iterable[str]) -> dict[str, bool | None]: ...
    def apply(self, ids: list[int], field: str, value: Any) -> dict[str, Any]: ...


# ---------------------------------------------------------------------------
# Locating Tekla on disk


def _dll_dirs(bin_dir: Path) -> list[Path]:
    """bin itself, plus Net48Runtime when present (some annual versions keep DLLs there)."""
    dirs = [bin_dir]
    runtime = bin_dir / "Net48Runtime"
    if runtime.is_dir():
        dirs.append(runtime)
    return dirs


def find_dll(bin_dir: Path, name: str) -> Path | None:
    for folder in _dll_dirs(bin_dir):
        candidate = folder / name
        if candidate.is_file():
            return candidate
    return None


def is_tekla_bin(bin_dir: Path | str | None) -> bool:
    if not bin_dir:
        return False
    path = Path(bin_dir)
    return path.is_dir() and all(find_dll(path, dll) for dll in REQUIRED_DLLS)


def version_from_path(path: Path | str) -> str | None:
    """'C:\\Program Files\\Tekla Structures\\2024.0\\bin' -> '2024.0'."""
    for part in reversed(Path(path).parts):
        match = re.fullmatch(r"(20\d{2}(?:\.\d+)?|\d{2}\.\d+)", part)
        if match:
            return match.group(1)
    return None


def _version_key(path: Path) -> tuple[int, ...]:
    version = version_from_path(path) or "0"
    return tuple(int(x) for x in re.findall(r"\d+", version))


def running_tekla_bins() -> list[Path]:
    """Folders of running TeklaStructures.exe processes (read-only query, Windows only)."""
    if sys.platform != "win32":
        return []
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "Get-Process -Name TeklaStructures -ErrorAction Ignore | ForEach-Object { $_.Path }"],
            capture_output=True, text=True, timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return []
    found: dict[str, Path] = {}
    for line in completed.stdout.splitlines():
        exe = Path(line.strip().strip('"'))
        if exe.name.lower() == "teklastructures.exe" and is_tekla_bin(exe.parent):
            found[os.path.normcase(str(exe.parent))] = exe.parent
    return list(found.values())


def installed_tekla_bins(roots: Iterable[Path] = INSTALL_ROOTS) -> list[Path]:
    """Installed '<root>\\<version>\\bin' folders, newest first."""
    found = []
    for root in roots:
        if not root.is_dir():
            continue
        for version_dir in root.iterdir():
            for candidate in (version_dir / "bin", version_dir / "nt" / "bin"):
                if is_tekla_bin(candidate):
                    found.append(candidate)
    return sorted(found, key=_version_key, reverse=True)


def find_tekla_bin() -> dict[str, Any]:
    """Pick the Tekla bin folder: env var, then the running process, then the newest install."""
    override = os.environ.get("VN_TEKLA_MCP_BIN", "").strip()
    if override:
        if not is_tekla_bin(override):
            raise TeklaError(
                "bien_moi_truong_sai",
                f"VN_TEKLA_MCP_BIN = {override} không chứa Tekla.Structures.dll và Tekla.Structures.Model.dll.",
                "Trỏ biến này tới thư mục bin của Tekla, ví dụ C:\\Program Files\\Tekla Structures\\2024.0\\bin.",
            )
        return {"thu_muc_bin": override, "phien_ban_thu_muc": version_from_path(override), "nguon": "VN_TEKLA_MCP_BIN"}
    running = running_tekla_bins()
    if len(running) > 1:
        raise TeklaError(
            "nhieu_phien_ban_tekla",
            "Đang mở nhiều phiên bản Tekla khác nhau: " + "; ".join(str(p) for p in running),
            "Đóng bớt, chỉ để một phiên bản Tekla, hoặc đặt biến VN_TEKLA_MCP_BIN.",
        )
    if running:
        return {"thu_muc_bin": str(running[0]), "phien_ban_thu_muc": version_from_path(running[0]), "nguon": "tien_trinh_dang_chay"}
    installed = installed_tekla_bins()
    if installed:
        return {"thu_muc_bin": str(installed[0]), "phien_ban_thu_muc": version_from_path(installed[0]), "nguon": "thu_muc_cai_dat"}
    raise TeklaError(
        "khong_tim_thay_tekla",
        "Không tìm thấy Tekla Structures trên máy (không có tiến trình TeklaStructures.exe, "
        "không thấy thư mục cài đặt quen thuộc).",
        "Mở Tekla Structures và một mô hình. Cài ở ổ khác thì đặt biến VN_TEKLA_MCP_BIN "
        "trỏ tới thư mục bin của Tekla.",
    )


# ---------------------------------------------------------------------------
# Small helpers for pythonnet values


def _unwrap(result: Any) -> tuple[bool, Any]:
    """pythonnet returns (return_value, ref/out values...) for methods with ref/out parameters."""
    if isinstance(result, tuple) and len(result) >= 2:
        return bool(result[0]), result[1]
    return False, None


def _report(obj: Any, name: str, kind: str) -> Any:
    """ModelObject.GetReportProperty(string, ref double|int|string).

    The placeholder type picks the overload. [Cần xác nhận lại] that pythonnet resolves the
    overload from the placeholder on every Tekla version.
    """
    placeholder = {"double": 0.0, "int": 0, "string": ""}[kind]
    try:
        ok, value = _unwrap(obj.GetReportProperty(name, placeholder))
    except Exception:  # noqa: BLE001 - a missing property must not stop the whole listing
        return None
    if not ok or value is None:
        return None
    if kind == "double":
        return float(value)
    if kind == "int":
        return int(value)
    return str(value)


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _iterate(enumerator: Any) -> Iterable[Any]:
    while enumerator.MoveNext():
        current = enumerator.Current
        if current is not None:
            yield current


# ---------------------------------------------------------------------------
# Real backend


class PythonnetTekla:
    """Talks to the running Tekla Structures through pythonnet. Create lazily, Windows only."""

    def __init__(self) -> None:
        self._env: dict[str, Any] | None = None
        self._model: Any = None
        self._ns: dict[str, Any] = {}

    # -- loading ------------------------------------------------------------

    def _load(self) -> None:
        if self._ns:
            return
        if sys.platform != "win32":
            raise TeklaError("khong_phai_windows", "Tekla Structures và Open API chỉ chạy trên Windows.")
        env = find_tekla_bin()
        try:
            from pythonnet import load  # type: ignore[import-not-found]
        except ImportError as exc:
            raise TeklaError(
                "chua_cai_pythonnet",
                "Chưa cài pythonnet, thư viện để Python gọi .NET của Tekla.",
                "Cài lại MCP kèm pythonnet: uvx --with pythonnet --from git+https://github.com/andyluu98/vn-tekla-mcp vn-tekla-mcp",
            ) from exc
        try:
            load("netfx")
        except RuntimeError as exc:
            if "already" not in str(exc).lower():
                raise TeklaError("khong_nap_duoc_net", f"Không khởi động được .NET Framework: {exc}",
                                 "Cài .NET Framework 4.8 và dùng Python 64-bit.") from exc
        import clr  # type: ignore[import-not-found]

        bin_dir = Path(env["thu_muc_bin"])
        for folder in _dll_dirs(bin_dir):
            if str(folder) not in sys.path:
                sys.path.append(str(folder))
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(folder))
        for name in REQUIRED_DLLS + OPTIONAL_DLLS:
            path = find_dll(bin_dir, name)
            if path is None:
                if name in REQUIRED_DLLS:
                    raise TeklaError("thieu_dll", f"Thư mục {bin_dir} thiếu {name}.",
                                     "Kiểm tra lại bản cài Tekla hoặc biến VN_TEKLA_MCP_BIN.")
                continue
            try:
                clr.AddReference(str(path))
            except Exception as exc:  # noqa: BLE001
                if name in REQUIRED_DLLS:
                    raise TeklaError("khong_nap_duoc_dll", f"Không nạp được {path}: {exc}",
                                     "Python phải là bản 64-bit; thử chạy lại sau khi mở Tekla.") from exc

        from Tekla.Structures import Identifier, TeklaStructuresInfo  # type: ignore[import-not-found]
        from Tekla.Structures.Model import Model, ModelObject, ModelObjectEnumerator  # type: ignore[import-not-found]

        self._ns = {"Identifier": Identifier, "TeklaStructuresInfo": TeklaStructuresInfo, "Model": Model,
                    "ModelObject": ModelObject, "ModelObjectEnumerator": ModelObjectEnumerator}
        self._env = env

    def _connect(self) -> Any:
        self._load()
        if self._model is not None and self._model.GetConnectionStatus():
            return self._model
        try:
            model = self._ns["Model"]()
            connected = bool(model.GetConnectionStatus())
        except Exception as exc:  # noqa: BLE001
            raise TeklaError("tekla_chua_mo", f"Không kết nối được Tekla: {exc}",
                             "Mở Tekla Structures và một mô hình rồi thử lại.") from exc
        if not connected:
            raise TeklaError("tekla_chua_mo", "Tekla Structures chưa chạy hoặc chưa mở mô hình.",
                             "Mở Tekla Structures, mở một mô hình rồi thử lại.")
        name = _text(model.GetInfo().ModelName)
        if not name:
            raise TeklaError("chua_mo_mo_hinh", "Tekla đang chạy nhưng chưa mở mô hình nào.",
                             "Mở một mô hình trong Tekla rồi thử lại.")
        self._model = model
        return model

    # -- reading ------------------------------------------------------------

    def status(self) -> dict[str, Any]:
        model = self._connect()
        info = model.GetInfo()
        try:
            version = _text(self._ns["TeklaStructuresInfo"].GetCurrentProgramVersion())
        except Exception:  # noqa: BLE001
            version = None
        return {
            "ket_noi": True,
            "ten_mo_hinh": _text(info.ModelName),
            "duong_dan": _text(info.ModelPath),
            "phien_ban_tekla": version or (self._env or {}).get("phien_ban_thu_muc"),
            "thu_muc_bin": (self._env or {}).get("thu_muc_bin"),
        }

    def _objects(self, *enum_names: str) -> Iterable[Any]:
        model = self._connect()
        self._ns["ModelObjectEnumerator"].AutoFetch = True
        selector = model.GetModelObjectSelector()
        kinds = self._ns["ModelObject"].ModelObjectEnum
        for name in enum_names:
            kind = getattr(kinds, name, None)  # BENT_PLATE etc. only exist in newer versions
            if kind is None:
                continue
            yield from _iterate(selector.GetAllObjectsWithType(kind))

    def _part_record(self, obj: Any) -> dict[str, Any]:
        phase_no, phase_name = None, None
        try:
            from Tekla.Structures.Model import Phase  # type: ignore[import-not-found]
            ok, phase = _unwrap(obj.GetPhase(Phase()))
            if ok and phase is not None:
                phase_no, phase_name = int(phase.PhaseNumber), _text(phase.PhaseName)
        except Exception:  # noqa: BLE001
            phase_no = _report(obj, "PHASE", "int")
        assembly_id = None
        try:
            assembly = obj.GetAssembly()
            if assembly is not None:
                assembly_id = int(assembly.Identifier.ID)
        except Exception:  # noqa: BLE001
            pass
        beam_type = getattr(obj, "Type", None)
        return {
            "id": int(obj.Identifier.ID),
            "kieu_doi_tuong": obj.GetType().Name,
            "kieu_dam": _text(beam_type) or None,
            "ten": _text(obj.Name),
            "profile": _text(obj.Profile.ProfileString),
            "vat_lieu": _text(obj.Material.MaterialString),
            "loai_vat_lieu": _report(obj, "MATERIAL_TYPE", "string") or "",
            "class": _text(obj.Class),
            "finish": _text(obj.Finish),
            "pha_so": phase_no,
            "pha_ten": phase_name,
            "khoi_luong_kg": _report(obj, "WEIGHT", "double"),
            "the_tich_mm3": _report(obj, "VOLUME", "double"),
            "chieu_dai_mm": _report(obj, "LENGTH", "double"),
            "assembly_id": assembly_id,
            "assembly_pos": _report(obj, "ASSEMBLY_POS", "string") or "",
            "part_pos": _report(obj, "PART_POS", "string") or "",
        }

    def _assembly_record(self, obj: Any) -> dict[str, Any]:
        main = None
        try:
            main = obj.GetMainPart()
        except Exception:  # noqa: BLE001
            pass
        try:
            count = int(obj.GetSecondaries().Count) + (1 if main is not None else 0)
        except Exception:  # noqa: BLE001
            count = None
        return {
            "id": int(obj.Identifier.ID),
            "assembly_pos": _report(obj, "ASSEMBLY_POS", "string") or "",
            "ten": _text(getattr(obj, "Name", "")),
            "khoi_luong_kg": _report(obj, "WEIGHT", "double"),
            "profile_chinh": (_report(main, "PROFILE", "string") or "") if main is not None else "",
            "vat_lieu_chinh": (_report(main, "MATERIAL", "string") or "") if main is not None else "",
            "loai_vat_lieu": (_report(main, "MATERIAL_TYPE", "string") or "") if main is not None else "",
            "so_cau_kien": count,
        }

    def parts(self) -> list[dict[str, Any]]:
        return [self._part_record(o) for o in self._objects("BEAM", "POLYBEAM", "CONTOURPLATE", "BENT_PLATE", "LOFTED_PLATE")]

    def assemblies(self) -> list[dict[str, Any]]:
        return [self._assembly_record(o) for o in self._objects("ASSEMBLY")]

    def selected(self) -> list[dict[str, Any]]:
        self._connect()
        from Tekla.Structures.Model.UI import ModelObjectSelector as UiSelector  # type: ignore[import-not-found]

        records = []
        for obj in _iterate(UiSelector().GetSelectedObjects()):
            kind = obj.GetType().Name
            if hasattr(obj, "Profile") and hasattr(obj, "Material"):
                records.append(self._part_record(obj))
            elif kind == "Assembly":
                records.append({"kieu_doi_tuong": kind, **self._assembly_record(obj)})
            else:
                records.append({"id": int(obj.Identifier.ID), "kieu_doi_tuong": kind})
        return records

    def phases(self) -> list[dict[str, Any]]:
        model = self._connect()
        return [{"so": int(p.PhaseNumber), "ten": _text(p.PhaseName)} for p in model.GetPhases()]

    def profiles_exist(self, names: Iterable[str]) -> dict[str, bool | None]:
        self._connect()
        try:
            from Tekla.Structures.Catalogs import LibraryProfileItem, ParametricProfileItem  # type: ignore[import-not-found]
        except Exception:  # noqa: BLE001
            return {name: None for name in names}
        result: dict[str, bool | None] = {}
        for name in names:
            try:
                ok = bool(LibraryProfileItem().Select(name)) or bool(ParametricProfileItem().SelectByProfileName(name))
            except Exception:  # noqa: BLE001
                ok = None
            result[name] = ok
        return result

    # -- writing ------------------------------------------------------------

    def _read_field(self, obj: Any, field: str) -> Any:
        if field == "pha":
            return self._part_record(obj)["pha_so"]
        return _text(getattr(obj, WRITABLE_FIELDS[field]))

    def apply(self, ids: list[int], field: str, value: Any) -> dict[str, Any]:
        """Change one field on the given parts, CommitChanges once, then read every part again."""
        model = self._connect()
        identifier = self._ns["Identifier"]
        phase_obj = None
        if field == "pha":
            phase_obj = next((p for p in model.GetPhases() if int(p.PhaseNumber) == int(value)), None)
            if phase_obj is None:
                raise TeklaError("pha_khong_ton_tai", f"Mô hình chưa có pha số {value}.",
                                 "Tạo pha trong Tekla (Phase Manager) trước rồi chạy lại.")
        rows = []
        for object_id in ids:
            obj = model.SelectModelObject(identifier(int(object_id)))
            if obj is None or not hasattr(obj, "Profile"):
                rows.append({"id": object_id, "ok": False, "ly_do": "Không tìm thấy cấu kiện"})
                continue
            before = self._read_field(obj, field)
            if field == "pha":
                ok = bool(obj.SetPhase(phase_obj))
            else:
                setattr(obj, WRITABLE_FIELDS[field], str(value))
                ok = bool(obj.Modify())
            rows.append({"id": object_id, "truoc": before, "ok": ok})
        committed = bool(model.CommitChanges())
        for row in rows:
            if "truoc" not in row:
                continue
            fresh = model.SelectModelObject(identifier(int(row["id"])))
            row["sau"] = self._read_field(fresh, field) if fresh is not None else None
        return {"commit": committed, "ket_qua": rows}


# ---------------------------------------------------------------------------
# Backend registry (tests swap in the fake)

_backend: Backend | None = None


def get_backend() -> Backend:
    global _backend
    if _backend is None:
        _backend = PythonnetTekla()
    return _backend


def set_backend(backend: Backend | None) -> None:
    global _backend
    _backend = backend
