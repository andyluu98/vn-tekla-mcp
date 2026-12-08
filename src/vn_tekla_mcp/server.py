"""vn-tekla-mcp: MCP server with fixed Vietnamese tools for Tekla Structures.

Talks to the running Tekla Structures through the Tekla Open API (.NET) loaded with
pythonnet. All Tekla calls go through one worker thread. Only ``dat_thuoc_tinh`` changes
the model, and only with dry_run=False and xac_nhan=True.
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import __version__, excel, tekla_api, tong_hop
from .tekla_api import TeklaError

INSTRUCTIONS = """\
vn-tekla-mcp đọc mô hình Tekla Structures đang mở qua Tekla Open API và trả số liệu đã đổi sang m, m³, kg, tấn.

Quy tắc:
- Gọi kiem_tra_ket_noi trước. Không kết nối được thì hướng dẫn người dùng theo 'goi_y'.
- Số liệu lấy từ mô hình Tekla, chưa phải bản vẽ phát hành. Khi báo cáo, ghi rõ nguồn là mô hình Tekla
  (tên mô hình, thuộc tính báo cáo WEIGHT, VOLUME...). Không tự cộng, không làm tròn lại số đã trả.
- Không tự điền đơn giá, hao hụt, mã định mức. Chỗ thiếu ghi [Chờ bổ sung].
- Mark cấu kiện lắp (ASSEMBLY_POS) chỉ đúng sau khi chạy Numbering trong Tekla: nhắc người dùng.
- dat_thuoc_tinh sửa mô hình: mặc định chỉ chạy thử (dry_run=True). Chỉ gọi dry_run=False, xac_nhan=True
  sau khi người dùng xem danh sách chạy thử và đồng ý rõ ràng. Ghi xong công cụ tự đọc lại để kiểm.
"""

mcp = MCPServer(name="vn-tekla-mcp", instructions=INSTRUCTIONS, version=__version__)

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITES_FILE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
MODIFIES_MODEL = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)

# .NET objects from pythonnet stay on one thread.
_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tekla")

MAX_WRITE = 500
MAX_TEXT = 120


async def _call(func: Callable[..., Any], *args: Any) -> Any:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_EXECUTOR, func, *args)


def _error(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, TeklaError):
        return exc.to_dict()
    if isinstance(exc, ValueError):
        return {"loi": "dau_vao_khong_hop_le", "thong_bao": str(exc)}
    return {"loi": "loi_khong_ro", "thong_bao": f"{type(exc).__name__}: {exc}"}


def _text_filter(value: str | None, label: str) -> str | None:
    if value is None:
        return None
    value = str(value).strip()
    if len(value) > MAX_TEXT:
        raise ValueError(f"'{label}' dài quá {MAX_TEXT} ký tự.")
    return value or None


def _filters(ids: list[int] | None, loc_ten: str | None, loc_profile: str | None, loc_vat_lieu: str | None,
             loc_pha: int | None, loc_loai: str | None) -> dict[str, Any]:
    if ids is not None:
        if len(ids) > MAX_WRITE * 4:
            raise ValueError("Danh sách id quá dài.")
        if any(not isinstance(i, int) or isinstance(i, bool) or i <= 0 for i in ids):
            raise ValueError("id phải là số nguyên dương (Identifier.ID của Tekla).")
    if loc_pha is not None and (not isinstance(loc_pha, int) or loc_pha < 0):
        raise ValueError("loc_pha phải là số pha (số nguyên không âm).")
    return {"ids": ids or None, "ten": _text_filter(loc_ten, "loc_ten"),
            "profile": _text_filter(loc_profile, "loc_profile"),
            "vat_lieu": _text_filter(loc_vat_lieu, "loc_vat_lieu"), "pha": loc_pha,
            "loai": _text_filter(loc_loai, "loc_loai")}


def _describe(filters: dict[str, Any]) -> str:
    names = {"ids": "id", "ten": "tên", "profile": "tiết diện", "vat_lieu": "vật liệu", "pha": "pha", "loai": "loại"}
    parts = [f"{names[k]} = {v if k != 'ids' else len(v)}" for k, v in filters.items() if v not in (None, [])]
    return "; ".join(parts)


async def _parts(filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    parts = await _call(tekla_api.get_backend().parts)
    return tong_hop.loc(parts, **filters) if filters else parts


async def _status() -> dict[str, Any]:
    return await _call(tekla_api.get_backend().status)


@mcp.tool(annotations=READ_ONLY)
async def kiem_tra_ket_noi() -> dict[str, Any]:
    """Kiểm tra Tekla Structures có đang mở mô hình không: tên mô hình, đường dẫn, phiên bản. Gọi đầu tiên."""
    backend = tekla_api.get_backend()
    data: dict[str, Any] = {"phien_ban_mcp": __version__}
    if isinstance(backend, tekla_api.PythonnetTekla):
        data["co_pythonnet"] = importlib.util.find_spec("pythonnet") is not None
    try:
        data.update({"ket_noi": True, **(await _call(backend.status))})
    except TeklaError as exc:
        data.update({"ket_noi": False, **exc.to_dict()})
    except Exception as exc:  # noqa: BLE001
        data.update({"ket_noi": False, **_error(exc)})
    return data


@mcp.tool(annotations=READ_ONLY)
async def thong_tin_mo_hinh() -> dict[str, Any]:
    """Tên mô hình, phiên bản Tekla, các pha, số cấu kiện thép, bê tông, khác và số cấu kiện lắp."""
    try:
        backend = tekla_api.get_backend()
        status = await _call(backend.status)
        phases = await _call(backend.phases)
        parts = await _parts()
        assemblies = await _call(backend.assemblies)
    except Exception as exc:  # noqa: BLE001
        return _error(exc)
    groups = {"thep": 0, "be_tong": 0, "go": 0, "khac": 0}
    for part in parts:
        groups[tong_hop.nhom_vat_lieu(part)[0]] += 1
    return {**status, "pha": phases, "so_cau_kien": len(parts), "theo_nhom_vat_lieu": groups,
            "so_cau_kien_lap": len(assemblies)}


@mcp.tool(annotations=READ_ONLY)
async def dem_cau_kien(theo: str = "loai", loc_ten: str | None = None, loc_profile: str | None = None,
                       loc_vat_lieu: str | None = None, loc_pha: int | None = None,
                       loc_loai: str | None = None) -> dict[str, Any]:
    """Đếm cấu kiện (part) theo nhóm.

    theo: loai (cột, dầm, tấm, móng...), profile (tiết diện), vat_lieu, pha, ten, class, loai_vat_lieu.
    loc_*: lọc trước khi đếm; chữ không phân biệt hoa thường, dấu (ví dụ loc_loai="cot", loc_profile="HEA").
    """
    try:
        filters = _filters(None, loc_ten, loc_profile, loc_vat_lieu, loc_pha, loc_loai)
        data = tong_hop.dem_cau_kien(await _parts(filters), theo)
    except Exception as exc:  # noqa: BLE001
        return _error(exc)
    data["bo_loc"] = _describe(filters) or "Toàn bộ mô hình"
    return data


@mcp.tool(annotations=READ_ONLY)
async def thong_ke_thep(loc_pha: int | None = None, loc_loai: str | None = None,
                        loc_profile: str | None = None) -> dict[str, Any]:
    """Khối lượng thép (kg, tấn) theo tiết diện, vật liệu, cấu kiện lắp; tổng chiều dài (m).

    Cấu kiện thép: MATERIAL_TYPE = STEEL (trống thì theo tên vật liệu S275, SS400, CT3...).
    Chưa gồm bu lông, mối hàn, sơn.
    """
    try:
        filters = _filters(None, None, loc_profile, None, loc_pha, loc_loai)
        data = tong_hop.thong_ke_thep(await _parts(filters))
        data["mo_hinh"] = (await _status()).get("ten_mo_hinh")
    except Exception as exc:  # noqa: BLE001
        return _error(exc)
    data["bo_loc"] = _describe(filters) or "Toàn bộ mô hình"
    return data


@mcp.tool(annotations=READ_ONLY)
async def thong_ke_be_tong(loc_pha: int | None = None, loc_loai: str | None = None) -> dict[str, Any]:
    """Thể tích bê tông (m³) theo loại cấu kiện (cột, dầm, sàn, móng...) và cấp bê tông (vật liệu Tekla).

    Cấu kiện bê tông: MATERIAL_TYPE = CONCRETE (trống thì theo tên vật liệu C25/30, B20...).
    VOLUME của Tekla đã trừ lỗ, vết cắt.
    """
    try:
        filters = _filters(None, None, None, None, loc_pha, loc_loai)
        data = tong_hop.thong_ke_be_tong(await _parts(filters))
        data["mo_hinh"] = (await _status()).get("ten_mo_hinh")
    except Exception as exc:  # noqa: BLE001
        return _error(exc)
    data["bo_loc"] = _describe(filters) or "Toàn bộ mô hình"
    return data


@mcp.tool(annotations=READ_ONLY)
async def danh_sach_cau_kien_lap(chi_thep: bool = True, gioi_han: int = 300) -> dict[str, Any]:
    """Cấu kiện lắp (assembly) theo mark: số lượng, khối lượng 1 cái, tổng (kg, tấn).

    chi_thep=True: chỉ cấu kiện lắp có cấu kiện chính bằng thép. gioi_han: số mark tối đa trả về (1 đến 2000).
    Mark chỉ đúng sau khi chạy Numbering trong Tekla.
    """
    try:
        if not 1 <= gioi_han <= 2000:
            raise ValueError("gioi_han phải từ 1 đến 2000.")
        data = tong_hop.cau_kien_lap(await _call(tekla_api.get_backend().assemblies), chi_thep=chi_thep)
    except Exception as exc:  # noqa: BLE001
        return _error(exc)
    if len(data["danh_sach"]) > gioi_han:
        data["danh_sach"] = data["danh_sach"][:gioi_han]
        data["bi_cat_bot"] = True
    return data


@mcp.tool(annotations=READ_ONLY)
async def cau_kien_dang_chon() -> dict[str, Any]:
    """Đọc các đối tượng người dùng đang chọn trong Tekla (tối đa 200 dòng chi tiết) và tổng khối lượng."""
    try:
        selected = await _call(tekla_api.get_backend().selected)
    except Exception as exc:  # noqa: BLE001
        return _error(exc)
    parts = [p for p in selected if "profile" in p]
    weight = sum(p["khoi_luong_kg"] for p in parts if p.get("khoi_luong_kg") is not None)
    data: dict[str, Any] = {
        "so_doi_tuong": len(selected),
        "so_cau_kien": len(parts),
        "tong_khoi_luong_kg": round(weight, 2),
        "tong_khoi_luong_tan": round(weight / tong_hop.KG_PER_TON, 3),
        "chi_tiet": [tong_hop.hien_thi_cau_kien(p) for p in selected[:200]],
        "don_vi": tong_hop.DON_VI,
    }
    if not selected:
        data["goi_y"] = "Chưa chọn đối tượng nào. Chọn cấu kiện trong Tekla rồi hỏi lại."
    if len(selected) > 200:
        data["bi_cat_bot"] = True
    return data


@mcp.tool(annotations=READ_ONLY)
async def kiem_tra_thuoc_tinh(gioi_han_id: int = 200) -> dict[str, Any]:
    """Rà cấu kiện thiếu tên, còn tên mặc định, thiếu vật liệu, thiếu pha, tiết diện lạ (không có trong catalog).

    Trả danh sách id từng lỗi (tối đa gioi_han_id mỗi lỗi) để chọn lại trong Tekla.
    """
    try:
        if not 1 <= gioi_han_id <= 2000:
            raise ValueError("gioi_han_id phải từ 1 đến 2000.")
        backend = tekla_api.get_backend()
        parts = await _parts()
        names = sorted({p["profile"] for p in parts if p.get("profile")})
        profile_ok = await _call(backend.profiles_exist, names)
        data = tong_hop.kiem_tra_thuoc_tinh(parts, profile_ok, gioi_han_id)
    except Exception as exc:  # noqa: BLE001
        return _error(exc)
    return data


@mcp.tool(annotations=WRITES_FILE)
async def xuat_excel(thu_muc: str | None = None, loc_pha: int | None = None) -> dict[str, Any]:
    """Xuất bảng thống kê thép, bê tông, cấu kiện lắp ra Excel (Times New Roman, có công thức tổng).

    thu_muc: thư mục tuyệt đối; bỏ trống thì lưu vào Documents\\vn-tekla-mcp.
    File đánh số NN_ và không bao giờ ghi đè. Hao hụt, mã hiệu để trống cho kỹ sư điền.
    Chỉ đọc mô hình, không sửa gì trong Tekla.
    """
    try:
        folder = excel.check_folder(thu_muc)
        filters = _filters(None, None, None, None, loc_pha, None)
        backend = tekla_api.get_backend()
        status = await _call(backend.status)
        parts = await _parts(filters)
        assemblies = await _call(backend.assemblies)
        thep = tong_hop.thong_ke_thep(parts)
        be_tong = tong_hop.thong_ke_be_tong(parts)
        lap = tong_hop.cau_kien_lap(assemblies, chi_thep=True)
        path = await asyncio.to_thread(excel.write_workbook, folder, status, thep, be_tong, lap, _describe(filters))
    except Exception as exc:  # noqa: BLE001
        return _error(exc)
    return {
        "file": str(path),
        "mo_hinh": status.get("ten_mo_hinh"),
        "tong_thep_tan": thep["tong"]["khoi_luong_tan"],
        "tong_be_tong_m3": be_tong["tong"]["the_tich_m3"],
        "ghi_chu": "Khối lượng lấy từ mô hình Tekla; đối chiếu bản vẽ trước khi dùng. Hao hụt và mã hiệu [Chờ bổ sung].",
    }


def _check_value(truong: str, gia_tri: Any) -> Any:
    if truong not in tekla_api.WRITABLE_FIELDS:
        raise ValueError(f"truong phải là một trong: {', '.join(tekla_api.WRITABLE_FIELDS)}.")
    if truong == "pha":
        try:
            number = int(str(gia_tri).strip())
        except ValueError as exc:
            raise ValueError("Pha phải là số pha đã có trong mô hình, ví dụ 2.") from exc
        if number < 1:
            raise ValueError("Số pha phải từ 1 trở lên.")
        return number
    value = str(gia_tri).strip()
    if not value or len(value) > MAX_TEXT:
        raise ValueError(f"gia_tri không được trống và tối đa {MAX_TEXT} ký tự.")
    if any(ord(ch) < 32 for ch in value):
        raise ValueError("gia_tri không được chứa ký tự điều khiển.")
    return value


@mcp.tool(annotations=MODIFIES_MODEL)
async def dat_thuoc_tinh(truong: str, gia_tri: str, ids: list[int] | None = None, loc_ten: str | None = None,
                         loc_profile: str | None = None, loc_vat_lieu: str | None = None,
                         loc_pha: int | None = None, loc_loai: str | None = None,
                         dry_run: bool = True, xac_nhan: bool = False) -> dict[str, Any]:
    """Đặt một thuộc tính cho các cấu kiện theo bộ lọc (tối đa 500 cấu kiện).

    truong: ten (Name), class, finish, pha (số pha đã có trong mô hình).
    Phải có ít nhất một bộ lọc (ids hoặc loc_*).
    dry_run=True (mặc định): chỉ liệt kê cấu kiện sẽ đổi, giá trị cũ và mới; không sửa mô hình.
    Ghi thật chỉ khi dry_run=False VÀ xac_nhan=True, sau khi người dùng đồng ý rõ ràng.
    Ghi xong gọi CommitChanges một lần rồi đọc lại từng cấu kiện để kiểm.
    """
    try:
        value = _check_value(truong, gia_tri)
        filters = _filters(ids, loc_ten, loc_profile, loc_vat_lieu, loc_pha, loc_loai)
        if not _describe(filters):
            raise ValueError("Cần ít nhất một bộ lọc (ids hoặc loc_*) để không sửa nhầm cả mô hình.")
        targets = await _parts(filters)
    except Exception as exc:  # noqa: BLE001
        return _error(exc)
    if not targets:
        return {"so_cau_kien": 0, "bo_loc": _describe(filters), "thong_bao": "Không có cấu kiện nào khớp bộ lọc."}
    if len(targets) > MAX_WRITE:
        return {"loi": "qua_nhieu_cau_kien",
                "thong_bao": f"Bộ lọc khớp {len(targets)} cấu kiện, quá giới hạn {MAX_WRITE}. Thu hẹp bộ lọc."}

    current_key = {"ten": "ten", "class": "class", "finish": "finish", "pha": "pha_so"}[truong]
    preview = [{"id": p["id"], "loai": tong_hop.loai_cau_kien(p), "profile": p.get("profile"),
                "gia_tri_hien_tai": p.get(current_key), "gia_tri_moi": value} for p in targets]
    unchanged = sum(1 for row in preview if row["gia_tri_hien_tai"] == value)
    base = {"truong": truong, "gia_tri_moi": value, "bo_loc": _describe(filters),
            "so_cau_kien": len(targets), "so_da_dung_gia_tri": unchanged}

    if dry_run or not xac_nhan:
        note = ("Chưa ghi vì thiếu xac_nhan=True." if not dry_run else
                "Chạy thử: chưa sửa mô hình.")
        return {**base, "che_do": "chay_thu", "ket_qua": note,
                "xem_truoc": preview[:50], "bi_cat_bot": len(preview) > 50,
                "huong_dan": "Đưa danh sách này cho người dùng duyệt. Chỉ khi họ đồng ý rõ ràng mới gọi lại "
                             "với dry_run=False và xac_nhan=True."}

    try:
        result = await _call(tekla_api.get_backend().apply, [p["id"] for p in targets], truong, value)
    except Exception as exc:  # noqa: BLE001
        return {**base, "che_do": "ghi_that", **_error(exc)}
    rows = result.get("ket_qua", [])
    wrong = [r for r in rows if not r.get("ok") or r.get("sau") != value]
    return {
        **base,
        "che_do": "ghi_that",
        "commit": result.get("commit"),
        "so_dung_sau_khi_doc_lai": len(rows) - len(wrong),
        "so_sai": len(wrong),
        "loi_chi_tiet": wrong[:50],
        "ket_qua": ("Đã ghi và đọc lại khớp toàn bộ." if not wrong and result.get("commit")
                    else "Có cấu kiện chưa đổi đúng hoặc CommitChanges không thành công. Kiểm tra lại trong Tekla."),
        "goi_y": "Giá trị cũ nằm ở cột 'truoc' của từng dòng để ghi lại nếu cần (Undo trong Tekla với thay đổi "
                 "qua Open API: Cần xác nhận lại). Đổi tên, pha xong nên chạy lại Numbering.",
        "chi_tiet": rows[:50],
    }


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "cai-skill":
        from . import cai_skill
        sys.exit(cai_skill.main(sys.argv[2:]))
    mcp.run("stdio")


if __name__ == "__main__":
    main()
