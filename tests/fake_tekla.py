"""Fake Tekla backend: a small steel shed with concrete pad footings and a ground slab.

Same interface as ``tekla_api.PythonnetTekla`` but pure Python, so tests need neither Tekla
nor pythonnet. Units follow Tekla: mm, mm3, kg.

Model "Nha thep mau 12x18": 1 span 12 m, 3 bays of 6 m (4 frames).
- 8 columns HEA300 S275, 7000 mm, 88.3 kg/m (assembly C1, each with a PL20*400 base plate)
- 4 rafters IPE400 S275, 12000 mm, 66.3 kg/m (assembly B1)
- 6 purlin-level beams IPE200 S275, 6000 mm, 22.4 kg/m (assembly B2)
- 2 braces L70*7 SS400, 8485 mm, 7.38 kg/m (assembly X1, phase 2; one with an odd profile,
  one with no name)
- 8 pad footings C25/30 1500x1500x600 (cast units F1)
- 1 ground slab C30/37 12000x18000x150 (contour plate, cast unit S1)
- 1 part with no material (weight unknown)
Weights are illustrative, not catalogue values.
"""

from __future__ import annotations

import copy
from typing import Any, Iterable

from vn_tekla_mcp.tekla_api import TeklaError

CATALOG = {"HEA300", "IPE400", "IPE200", "L70*7", "PL20*400", "PL10*100"}
PHASES = [{"so": 1, "ten": "Giai doan 1"}, {"so": 2, "ten": "Giai doan 2"}]


def _part(pid, kind, beam_type, name, profile, material, mtype, length, weight, volume, asm_id, asm_pos,
          part_pos, phase=1, cls="3"):
    return {
        "id": pid, "kieu_doi_tuong": kind, "kieu_dam": beam_type, "ten": name, "profile": profile,
        "vat_lieu": material, "loai_vat_lieu": mtype, "class": cls, "finish": "",
        "pha_so": phase, "pha_ten": next((p["ten"] for p in PHASES if p["so"] == phase), None),
        "khoi_luong_kg": weight, "the_tich_mm3": volume, "chieu_dai_mm": length,
        "assembly_id": asm_id, "assembly_pos": asm_pos, "part_pos": part_pos,
    }


def build_model() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    parts: list[dict[str, Any]] = []
    assemblies: list[dict[str, Any]] = []
    next_id = [1000]

    def new_id() -> int:
        next_id[0] += 1
        return next_id[0]

    def add_assembly(pos: str, name: str, members: list[dict[str, Any]]) -> None:
        aid = new_id()
        for m in members:
            m["assembly_id"] = aid
            m["assembly_pos"] = pos
        main = members[0]
        weights = [m["khoi_luong_kg"] for m in members]
        assemblies.append({
            "id": aid, "assembly_pos": pos, "ten": name,
            "khoi_luong_kg": None if None in weights else sum(weights),
            "profile_chinh": main["profile"], "vat_lieu_chinh": main["vat_lieu"],
            "loai_vat_lieu": main["loai_vat_lieu"], "so_cau_kien": len(members),
        })
        parts.extend(members)

    for _ in range(8):
        col = _part(new_id(), "Beam", "COLUMN", "COT", "HEA300", "S275", "STEEL", 7000.0, 618.1, 7.87e7,
                    None, "", "p1")
        plate = _part(new_id(), "ContourPlate", None, "BAN DE", "PL20*400", "S275", "STEEL", 400.0, 25.12, 3.2e6,
                      None, "", "p2", cls="4")
        add_assembly("C1", "COT", [col, plate])
    for _ in range(4):
        add_assembly("B1", "KEO", [_part(new_id(), "Beam", "BEAM", "KEO", "IPE400", "S275", "STEEL", 12000.0,
                                         795.6, 1.013e8, None, "", "p3")])
    for _ in range(6):
        add_assembly("B2", "DAM", [_part(new_id(), "Beam", "BEAM", "DAM", "IPE200", "S275", "STEEL", 6000.0,
                                         134.4, 1.712e7, None, "", "p4")])
    add_assembly("X1", "GIANG", [_part(new_id(), "Beam", "BEAM", "GIANG", "L70*7", "SS400", "STEEL", 8485.0,
                                       62.62, 7.98e6, None, "", "p5", phase=2)])
    add_assembly("X1", "GIANG", [_part(new_id(), "Beam", "BEAM", "", "L70X7X", "SS400", "STEEL", 8485.0,
                                       62.62, 7.98e6, None, "", "p5", phase=2)])
    for _ in range(8):
        add_assembly("F1", "MONG", [_part(new_id(), "Beam", "PAD_FOOTING", "MONG", "1500*1500", "C25/30",
                                          "CONCRETE", 600.0, 3240.0, 1.35e9, None, "", "f1", cls="8")])
    add_assembly("S1", "SAN", [_part(new_id(), "ContourPlate", None, "SAN NEN", "150", "C30/37", "CONCRETE",
                                     18000.0, 77760.0, 3.24e10, None, "", "s1", cls="8")])
    # No material and no material type: weight unknown, class "khac".
    add_assembly("", "PLATE", [_part(new_id(), "ContourPlate", None, "PLATE", "PL10*100", "", "", 100.0, None,
                                     1.0e5, None, "", "", cls="99")])
    return parts, assemblies


class FakeTekla:
    def __init__(self, connected: bool = True) -> None:
        self.connected = connected
        self._parts, self._assemblies = build_model()
        self.selection: list[int] = []
        self.commits = 0
        self.fail_ids: set[int] = set()
        self.calls: list[tuple[str, Any]] = []

    def _check(self) -> None:
        if not self.connected:
            raise TeklaError("tekla_chua_mo", "Tekla Structures chưa chạy hoặc chưa mở mô hình.",
                             "Mở Tekla Structures, mở một mô hình rồi thử lại.")

    def status(self) -> dict[str, Any]:
        self._check()
        return {"ket_noi": True, "ten_mo_hinh": "Nha thep mau 12x18",
                "duong_dan": "C:\\TeklaStructuresModels\\Nha thep mau 12x18",
                "phien_ban_tekla": "2024.0", "thu_muc_bin": "C:\\Program Files\\Tekla Structures\\2024.0\\bin"}

    def parts(self) -> list[dict[str, Any]]:
        self._check()
        return copy.deepcopy(self._parts)

    def assemblies(self) -> list[dict[str, Any]]:
        self._check()
        return copy.deepcopy(self._assemblies)

    def selected(self) -> list[dict[str, Any]]:
        self._check()
        by_id = {p["id"]: p for p in self._parts}
        return [copy.deepcopy(by_id[i]) if i in by_id else {"id": i, "kieu_doi_tuong": "BoltArray"}
                for i in self.selection]

    def phases(self) -> list[dict[str, Any]]:
        self._check()
        return copy.deepcopy(PHASES)

    def profiles_exist(self, names: Iterable[str]) -> dict[str, bool | None]:
        # Concrete "profiles" like 1500*1500 are parametric in Tekla; treat digits-only shapes as valid.
        return {n: (n in CATALOG or n.replace("*", "").isdigit()) for n in names}

    def apply(self, ids: list[int], field: str, value: Any) -> dict[str, Any]:
        self._check()
        self.calls.append(("apply", (list(ids), field, value)))
        key = {"ten": "ten", "class": "class", "finish": "finish", "pha": "pha_so"}[field]
        if field == "pha" and value not in {p["so"] for p in PHASES}:
            raise TeklaError("pha_khong_ton_tai", f"Mô hình chưa có pha số {value}.")
        by_id = {p["id"]: p for p in self._parts}
        rows = []
        for pid in ids:
            part = by_id.get(pid)
            if part is None:
                rows.append({"id": pid, "ok": False, "ly_do": "Không tìm thấy cấu kiện"})
                continue
            before = part[key]
            if pid not in self.fail_ids:
                part[key] = value
            rows.append({"id": pid, "truoc": before, "ok": pid not in self.fail_ids})
        self.commits += 1
        for row in rows:
            if "truoc" in row:
                row["sau"] = by_id[row["id"]][key]
        return {"commit": True, "ket_qua": rows}
