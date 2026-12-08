"""Pure aggregation of Tekla part and assembly records (no Tekla, no pythonnet).

Tekla units in: mm, mm3, kg. Out: m, m3, kg and tonnes. Sums use full precision; values are
rounded only when the result dict is built (kg 2 digits, tonnes 3, m 2, m3 3).
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from typing import Any, Iterable

MM_PER_M = 1000.0
MM3_PER_M3 = 1e9
KG_PER_TON = 1000.0

DON_VI = {
    "chieu_dai": "m (Tekla trả mm, đã chia 1000)",
    "the_tich": "m³ (Tekla trả mm³, đã chia 10^9)",
    "khoi_luong": "kg và tấn (Tekla trả kg, tấn = kg / 1000)",
}

# Beam.Type values ([Cần xác nhận lại] full list per version) and object kinds in Vietnamese.
LOAI_THEO_KIEU_DAM = {
    "COLUMN": "Cột",
    "BEAM": "Dầm",
    "PANEL": "Tấm tường",
    "SLAB": "Sàn",
    "PAD_FOOTING": "Móng đơn",
    "STRIP_FOOTING": "Móng băng",
}
LOAI_THEO_DOI_TUONG = {
    "ContourPlate": "Tấm (contour plate)",
    "PolyBeam": "Dầm đa đoạn",
    "BentPlate": "Tấm gấp",
    "LoftedPlate": "Tấm cong",
    "Beam": "Dầm",
}

# Fallback when MATERIAL_TYPE is empty: common steel and concrete names in Vietnam.
_STEEL_NAME = re.compile(r"^(S\d{3}|SS\d{3}|Q\d{3}|CC?T\d{2}|A\d{2,3}|SM\d{3}|STEEL|THEP)", re.I)
_CONCRETE_NAME = re.compile(r"^(C\d{2,3}/\d{2,3}|C\d{2}|B\d{2}(\.\d)?|M\d{3}|CONCRETE|BT|BE ?TONG)", re.I)

THEO_HOP_LE = {"loai", "profile", "vat_lieu", "pha", "ten", "class", "loai_vat_lieu"}


def normalize(text: str) -> str:
    """Lowercase, strip Vietnamese accents (đ -> d) for matching."""
    text = (text or "").replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn").lower().strip()


def _r(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)


def loai_cau_kien(part: dict[str, Any]) -> str:
    beam_type = (part.get("kieu_dam") or "").upper()
    if beam_type in LOAI_THEO_KIEU_DAM:
        return LOAI_THEO_KIEU_DAM[beam_type]
    kind = part.get("kieu_doi_tuong") or ""
    if kind == "ContourPlate" and nhom_vat_lieu(part)[0] == "be_tong":
        return "Sàn, tấm bê tông"
    return LOAI_THEO_DOI_TUONG.get(kind, kind or "Không rõ")


def nhom_vat_lieu(part: dict[str, Any]) -> tuple[str, str]:
    """('thep' | 'be_tong' | 'go' | 'khac', how it was decided)."""
    material_type = (part.get("loai_vat_lieu") or "").upper()
    if material_type == "STEEL":
        return "thep", "MATERIAL_TYPE"
    if material_type == "CONCRETE":
        return "be_tong", "MATERIAL_TYPE"
    if material_type == "TIMBER":
        return "go", "MATERIAL_TYPE"
    if material_type:
        return "khac", "MATERIAL_TYPE"
    name = part.get("vat_lieu") or ""
    if _STEEL_NAME.match(name):
        return "thep", "tên vật liệu"
    if _CONCRETE_NAME.match(name):
        return "be_tong", "tên vật liệu"
    return "khac", "tên vật liệu"


def loc(parts: Iterable[dict[str, Any]], ids: list[int] | None = None, ten: str | None = None,
        profile: str | None = None, vat_lieu: str | None = None, pha: int | None = None,
        loai: str | None = None) -> list[dict[str, Any]]:
    """Filter parts. Text filters are case- and accent-insensitive 'contains' matches."""
    id_set = set(ids) if ids else None
    out = []
    for part in parts:
        if id_set is not None and part.get("id") not in id_set:
            continue
        if ten and normalize(ten) not in normalize(part.get("ten") or ""):
            continue
        if profile and normalize(profile) not in normalize(part.get("profile") or ""):
            continue
        if vat_lieu and normalize(vat_lieu) not in normalize(part.get("vat_lieu") or ""):
            continue
        if pha is not None and part.get("pha_so") != pha:
            continue
        if loai and normalize(loai) not in normalize(loai_cau_kien(part)):
            continue
        out.append(part)
    return out


def _key(part: dict[str, Any], theo: str) -> str:
    if theo == "loai":
        return loai_cau_kien(part)
    if theo == "pha":
        number = part.get("pha_so")
        if number is None:
            return "(chưa có pha)"
        return f"{number}: {part.get('pha_ten') or ''}".rstrip(": ").strip()
    value = part.get(theo) or ""
    return value or "(trống)"


def dem_cau_kien(parts: list[dict[str, Any]], theo: str = "loai") -> dict[str, Any]:
    if theo not in THEO_HOP_LE:
        raise ValueError(f"'theo' phải là một trong: {', '.join(sorted(THEO_HOP_LE))}.")
    counts: dict[str, int] = defaultdict(int)
    for part in parts:
        counts[_key(part, theo)] += 1
    groups = [{"nhom": k, "so_luong": v} for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    return {"theo": theo, "tong_so_cau_kien": len(parts), "nhom": groups}


def _sum(values: Iterable[float | None]) -> tuple[float, int]:
    total, missing = 0.0, 0
    for value in values:
        if value is None:
            missing += 1
        else:
            total += value
    return total, missing


def thong_ke_thep(parts: list[dict[str, Any]], gioi_han_id: int = 200) -> dict[str, Any]:
    steel = [p for p in parts if nhom_vat_lieu(p)[0] == "thep"]
    by_name = sum(1 for p in steel if nhom_vat_lieu(p)[1] != "MATERIAL_TYPE")

    def group(key_fn) -> list[dict[str, Any]]:
        buckets: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
        for part in steel:
            buckets[key_fn(part)].append(part)
        rows = []
        for key, items in buckets.items():
            kg, _ = _sum(p.get("khoi_luong_kg") for p in items)
            mm, _ = _sum(p.get("chieu_dai_mm") for p in items)
            rows.append({"key": key, "so_luong": len(items), "tong_dai_m": mm / MM_PER_M,
                         "khoi_luong_kg": kg})
        return sorted(rows, key=lambda r: -r["khoi_luong_kg"])

    theo_tiet_dien = [{"profile": r["key"][0] or "(trống)", "vat_lieu": r["key"][1] or "(trống)",
                       "so_luong": r["so_luong"], "tong_dai_m": _r(r["tong_dai_m"], 2),
                       "khoi_luong_kg": _r(r["khoi_luong_kg"], 2),
                       "khoi_luong_tan": _r(r["khoi_luong_kg"] / KG_PER_TON, 3)}
                      for r in group(lambda p: (p.get("profile") or "", p.get("vat_lieu") or ""))]
    theo_vat_lieu = [{"vat_lieu": r["key"][0] or "(trống)", "so_luong": r["so_luong"],
                      "khoi_luong_kg": _r(r["khoi_luong_kg"], 2),
                      "khoi_luong_tan": _r(r["khoi_luong_kg"] / KG_PER_TON, 3)}
                     for r in group(lambda p: (p.get("vat_lieu") or "",))]
    theo_cau_kien_lap = [{"assembly_pos": r["key"][0] or "(chưa đánh số)", "so_cau_kien": r["so_luong"],
                          "khoi_luong_kg": _r(r["khoi_luong_kg"], 2),
                          "khoi_luong_tan": _r(r["khoi_luong_kg"] / KG_PER_TON, 3)}
                         for r in group(lambda p: (p.get("assembly_pos") or "",))]

    kg, missing_kg = _sum(p.get("khoi_luong_kg") for p in steel)
    mm, _ = _sum(p.get("chieu_dai_mm") for p in steel)
    data: dict[str, Any] = {
        "tong": {"so_cau_kien": len(steel), "tong_dai_m": _r(mm / MM_PER_M, 2),
                 "khoi_luong_kg": _r(kg, 2), "khoi_luong_tan": _r(kg / KG_PER_TON, 3)},
        "theo_tiet_dien": theo_tiet_dien,
        "theo_vat_lieu": theo_vat_lieu,
        "theo_cau_kien_lap": theo_cau_kien_lap,
        "don_vi": DON_VI,
        "nguon": "Thuộc tính báo cáo Tekla: WEIGHT, LENGTH, PROFILE, MATERIAL, ASSEMBLY_POS",
    }
    if missing_kg:
        data["thieu_khoi_luong"] = {
            "so_cau_kien": missing_kg,
            "ids": [p["id"] for p in steel if p.get("khoi_luong_kg") is None][:gioi_han_id],
            "ghi_chu": "Cần xác nhận lại: Tekla không trả WEIGHT cho các cấu kiện này, tổng đang thiếu phần của chúng.",
        }
    if by_name:
        data["ghi_chu_phan_loai"] = (f"{by_name} cấu kiện không có MATERIAL_TYPE, được xếp vào thép theo tên vật liệu. "
                                     "Cần xác nhận lại.")
    return data


def thong_ke_be_tong(parts: list[dict[str, Any]], gioi_han_id: int = 200) -> dict[str, Any]:
    concrete = [p for p in parts if nhom_vat_lieu(p)[0] == "be_tong"]
    buckets: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    grades: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for part in concrete:
        buckets[(loai_cau_kien(part), part.get("vat_lieu") or "(trống)")].append(part)
        grades[part.get("vat_lieu") or "(trống)"].append(part)

    def volume(items) -> float:
        return _sum(p.get("the_tich_mm3") for p in items)[0] / MM3_PER_M3

    rows = [{"loai_cau_kien": k[0], "cap_be_tong": k[1], "so_luong": len(v), "the_tich_m3": volume(v)}
            for k, v in buckets.items()]
    rows.sort(key=lambda r: (r["loai_cau_kien"], r["cap_be_tong"]))
    total_mm3, missing = _sum(p.get("the_tich_mm3") for p in concrete)
    data: dict[str, Any] = {
        "tong": {"so_cau_kien": len(concrete), "the_tich_m3": _r(total_mm3 / MM3_PER_M3, 3)},
        "theo_loai_va_cap": [{**r, "the_tich_m3": _r(r["the_tich_m3"], 3)} for r in rows],
        "theo_cap": [{"cap_be_tong": k, "so_luong": len(v), "the_tich_m3": _r(volume(v), 3)}
                     for k, v in sorted(grades.items())],
        "don_vi": DON_VI,
        "nguon": "Thuộc tính báo cáo Tekla: VOLUME (đã trừ lỗ, vết cắt), MATERIAL",
        "ghi_chu": "Cấp bê tông lấy nguyên tên vật liệu trong Tekla (ví dụ C25/30, B20); không tự quy đổi mác.",
    }
    if missing:
        data["thieu_the_tich"] = {
            "so_cau_kien": missing,
            "ids": [p["id"] for p in concrete if p.get("the_tich_mm3") is None][:gioi_han_id],
            "ghi_chu": "Cần xác nhận lại: Tekla không trả VOLUME cho các cấu kiện này.",
        }
    return data


def cau_kien_lap(assemblies: list[dict[str, Any]], chi_thep: bool = False) -> dict[str, Any]:
    """Group assemblies by mark (ASSEMBLY_POS): count, unit weight, total weight."""
    items = assemblies
    if chi_thep:
        items = [a for a in items if (a.get("loai_vat_lieu") or "").upper() == "STEEL"
                 or (not a.get("loai_vat_lieu") and _STEEL_NAME.match(a.get("vat_lieu_chinh") or ""))]
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for assembly in items:
        buckets[assembly.get("assembly_pos") or "(chưa đánh số)"].append(assembly)
    rows = []
    for mark, group in buckets.items():
        weights = [a.get("khoi_luong_kg") for a in group]
        total, missing = _sum(weights)
        known = [w for w in weights if w is not None]
        row = {
            "assembly_pos": mark,
            "ten": group[0].get("ten") or "",
            "profile_chinh": group[0].get("profile_chinh") or "",
            "vat_lieu_chinh": group[0].get("vat_lieu_chinh") or "",
            "so_luong": len(group),
            "khoi_luong_1_kg": _r(known[0], 2) if known else None,
            "tong_kg": _r(total, 2),
            "tong_tan": _r(total / KG_PER_TON, 3),
        }
        if known and max(known) - min(known) > 0.01:
            row["canh_bao"] = "Cùng mark nhưng khối lượng khác nhau: chưa đánh số lại (Numbering)? Cần xác nhận lại."
        if missing:
            row["canh_bao"] = "Có cấu kiện lắp không trả WEIGHT. Cần xác nhận lại."
        rows.append(row)
    rows.sort(key=lambda r: r["assembly_pos"])
    total, _ = _sum(a.get("khoi_luong_kg") for a in items)
    return {
        "tong": {"so_cau_kien_lap": len(items), "so_mark": len(rows),
                 "khoi_luong_kg": _r(total, 2), "khoi_luong_tan": _r(total / KG_PER_TON, 3)},
        "danh_sach": rows,
        "don_vi": DON_VI,
        "nguon": "Tekla Assembly: ASSEMBLY_POS, WEIGHT; tiết diện, vật liệu của cấu kiện chính",
        "ghi_chu": "Mark chỉ đúng sau khi chạy Numbering trong Tekla.",
    }


# Names Tekla gives by default; worth renaming before issuing drawings.
TEN_MAC_DINH = {"BEAM", "COLUMN", "PLATE", "PANEL", "SLAB", "FOOTING", "PAD FOOTING", "STRIP FOOTING", "POLYBEAM"}


def kiem_tra_thuoc_tinh(parts: list[dict[str, Any]], profile_ok: dict[str, bool | None],
                        gioi_han_id: int = 200) -> dict[str, Any]:
    checks: dict[str, list[int]] = {
        "thieu_ten": [], "ten_mac_dinh": [], "thieu_vat_lieu": [], "thieu_profile": [],
        "profile_khong_co_trong_catalog": [], "chua_co_pha": [], "chua_ro_loai_vat_lieu": [],
    }
    for part in parts:
        pid = part["id"]
        name = (part.get("ten") or "").strip()
        if not name:
            checks["thieu_ten"].append(pid)
        elif name.upper() in TEN_MAC_DINH:
            checks["ten_mac_dinh"].append(pid)
        if not part.get("vat_lieu"):
            checks["thieu_vat_lieu"].append(pid)
        profile = part.get("profile") or ""
        if not profile:
            checks["thieu_profile"].append(pid)
        elif profile_ok.get(profile) is False:
            checks["profile_khong_co_trong_catalog"].append(pid)
        if part.get("pha_so") is None:
            checks["chua_co_pha"].append(pid)
        if nhom_vat_lieu(part)[0] == "khac":
            checks["chua_ro_loai_vat_lieu"].append(pid)
    labels = {
        "thieu_ten": "Cấu kiện để trống tên (Name)",
        "ten_mac_dinh": "Cấu kiện còn tên mặc định của Tekla (BEAM, COLUMN, PLATE...)",
        "thieu_vat_lieu": "Cấu kiện chưa gán vật liệu",
        "thieu_profile": "Cấu kiện để trống tiết diện",
        "profile_khong_co_trong_catalog": "Tiết diện không tìm thấy trong catalog của Tekla",
        "chua_co_pha": "Không đọc được pha",
        "chua_ro_loai_vat_lieu": "Không xếp được vào thép hay bê tông (không vào thống kê)",
    }
    unknown = sorted({p.get("profile") for p in parts if p.get("profile") and profile_ok.get(p["profile"]) is False})
    unchecked = sorted(k for k, v in profile_ok.items() if v is None)
    result: dict[str, Any] = {"tong_so_cau_kien": len(parts), "van_de": []}
    for key, ids in checks.items():
        if ids:
            result["van_de"].append({"ma": key, "mo_ta": labels[key], "so_luong": len(ids),
                                     "ids": ids[:gioi_han_id], "bi_cat_bot": len(ids) > gioi_han_id})
    result["profile_la"] = unknown
    if unchecked:
        result["profile_chua_kiem"] = unchecked
        result["ghi_chu"] = "Một số tiết diện chưa kiểm được với catalog (thiếu Tekla.Structures.Catalogs). Cần xác nhận lại."
    result["dat"] = not result["van_de"]
    return result


def hien_thi_cau_kien(part: dict[str, Any]) -> dict[str, Any]:
    """One part converted to Vietnamese units, for listing selected objects."""
    if "profile" not in part:
        return dict(part)
    weight, volume, length = part.get("khoi_luong_kg"), part.get("the_tich_mm3"), part.get("chieu_dai_mm")
    return {
        "id": part.get("id"),
        "loai": loai_cau_kien(part),
        "ten": part.get("ten") or "",
        "profile": part.get("profile") or "",
        "vat_lieu": part.get("vat_lieu") or "",
        "nhom_vat_lieu": nhom_vat_lieu(part)[0],
        "pha": _key(part, "pha"),
        "assembly_pos": part.get("assembly_pos") or "",
        "part_pos": part.get("part_pos") or "",
        "chieu_dai_m": _r(length / MM_PER_M, 3) if length is not None else None,
        "the_tich_m3": _r(volume / MM3_PER_M3, 4) if volume is not None else None,
        "khoi_luong_kg": _r(weight, 2),
    }
