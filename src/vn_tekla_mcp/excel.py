"""Write Tekla steel and concrete statistics to an Excel workbook (Vietnamese layout).

Times New Roman, title, unit and source rows, live formulas for tonnes and totals.
Files are numbered NN_ in the target folder and never overwritten.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .tong_hop import normalize

FONT = "Times New Roman"
THIN = Side(style="thin", color="999999")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEADER_FILL = PatternFill("solid", fgColor="DDEBF7")
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
TOTAL_FILL = PatternFill("solid", fgColor="F2F2F2")
CHO_BO_SUNG = "[Chờ bổ sung]"
_NUMBERED = re.compile(r"^(\d{2,3})_")
_FORMULA_START = ("=", "+", "-", "@")

BOQ_HEADERS = [
    "STT", "Mã hiệu", "Tên công việc", "Đơn vị", "Diễn giải",
    "KL thiết kế", "Hao hụt (%)", "KL hao hụt", "KL mua", "Nguồn",
]


def default_folder() -> Path:
    return Path.home() / "Documents" / "vn-tekla-mcp"


def check_folder(folder: str | None) -> Path:
    """Absolute local folder; created if its parent exists. No network paths."""
    if not folder:
        path = default_folder()
        path.mkdir(parents=True, exist_ok=True)
        return path
    if folder.startswith("\\\\") or folder.startswith("//"):
        raise ValueError("Không ghi ra đường dẫn mạng. Chọn một thư mục trên máy.")
    path = Path(folder).expanduser()
    if not path.is_absolute():
        raise ValueError("Thư mục phải là đường dẫn tuyệt đối, ví dụ D:\\DuAn\\ThongKe.")
    path = path.resolve()
    if path.exists() and not path.is_dir():
        raise ValueError("Đường dẫn đã có nhưng không phải thư mục.")
    if not path.exists():
        if not path.parent.is_dir():
            raise ValueError("Thư mục cha không tồn tại.")
        path.mkdir()
    return path


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", normalize(text or "")).strip("-")
    return slug[:50] or "mo-hinh"


def next_file(folder: Path, title: str) -> Path:
    """NN_thong-ke-tekla-<mo-hinh>.xlsx with NN = highest number in the folder + 1."""
    numbers = [int(m.group(1)) for p in folder.iterdir() if (m := _NUMBERED.match(p.name))]
    number = (max(numbers) + 1) if numbers else 1
    while True:
        path = folder / f"{number:02d}_thong-ke-tekla-{_slug(title)}.xlsx"
        if not path.exists():
            return path
        number += 1


def _cell(ws, row: int, col: int, value: Any, bold: bool = False, number_format: str | None = None,
          fill: PatternFill | None = None):
    cell = ws.cell(row=row, column=col, value=value)
    if isinstance(value, str) and value[:1] in _FORMULA_START:
        cell.data_type = "s"  # text from the model is never a formula
    cell.font = Font(name=FONT, bold=bold)
    cell.border = BORDER
    if number_format:
        cell.number_format = number_format
    if fill:
        cell.fill = fill
    return cell


def _formula(ws, row: int, col: int, formula: str, number_format: str, bold: bool = False,
             fill: PatternFill | None = None):
    cell = ws.cell(row=row, column=col, value=formula)
    cell.font = Font(name=FONT, bold=bold)
    cell.border = BORDER
    cell.number_format = number_format
    if fill:
        cell.fill = fill
    return cell


def _sheet_head(ws, title: str, unit: str, source: str) -> int:
    """Title, unit and source rows. Returns the header row number."""
    ws.cell(row=1, column=1, value=title).font = Font(name=FONT, bold=True, size=13)
    ws.cell(row=2, column=1, value=f"Đơn vị: {unit}").font = Font(name=FONT, italic=True)
    ws.cell(row=3, column=1, value=f"Nguồn: {source}").font = Font(name=FONT, italic=True)
    return 5


def _headers(ws, row: int, headers: list[str]) -> None:
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=row, column=col, value=header)
        cell.font = Font(name=FONT, bold=True)
        cell.fill = HEADER_FILL
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = ws.cell(row=row + 1, column=1)


def _widths(ws, widths: list[int]) -> None:
    for col, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col)].width = width


def _sheet_khoi_luong(ws, model: str, thep: dict, be_tong: dict) -> None:
    head = _sheet_head(ws, f"BẢNG KHỐI LƯỢNG TỪ MÔ HÌNH TEKLA: {model}",
                       "tấn (thép), m³ (bê tông)",
                       "mô hình Tekla Structures, thuộc tính báo cáo WEIGHT, VOLUME; chưa đối chiếu bản vẽ")
    ws.cell(row=4, column=1, value=("Hao hụt (%) để kỹ sư điền theo định mức; mã hiệu " + CHO_BO_SUNG + ". "
                                    "Không có đơn giá.")).font = Font(name=FONT, italic=True)
    _headers(ws, head, BOQ_HEADERS)
    row = head + 1
    index = 1
    for g in thep.get("theo_tiet_dien", []):
        values = [index, CHO_BO_SUNG, f"Thép {g['profile']}, {g['vat_lieu']}", "tấn",
                  f"{g['so_luong']} cấu kiện, tổng dài {g['tong_dai_m']} m, {g['khoi_luong_kg']} kg",
                  g["khoi_luong_tan"]]
        for col, value in enumerate(values, start=1):
            _cell(ws, row, col, value, number_format="#,##0.000" if col == 6 else None)
        _cell(ws, row, 10, "Tekla: WEIGHT theo PROFILE, MATERIAL")
        row, index = _boq_formulas(ws, row, "#,##0.000"), index + 1
    for g in be_tong.get("theo_loai_va_cap", []):
        values = [index, CHO_BO_SUNG, f"Bê tông {g['loai_cau_kien']}, {g['cap_be_tong']}", "m³",
                  f"{g['so_luong']} cấu kiện", g["the_tich_m3"]]
        for col, value in enumerate(values, start=1):
            _cell(ws, row, col, value, number_format="#,##0.000" if col == 6 else None)
        _cell(ws, row, 10, "Tekla: VOLUME theo loại cấu kiện, MATERIAL")
        row, index = _boq_formulas(ws, row, "#,##0.000"), index + 1
    _widths(ws, [6, 16, 42, 8, 46, 14, 12, 14, 14, 40])


def _boq_formulas(ws, row: int, fmt: str) -> int:
    _cell(ws, row, 7, None, fill=INPUT_FILL)
    _formula(ws, row, 8, f'=IF(G{row}="","",F{row}*G{row}/100)', fmt)
    _formula(ws, row, 9, f'=IF(G{row}="","",F{row}+H{row})', fmt)
    return row + 1


def _total_row(ws, row: int, first: int, label_col: int, sum_cols: dict[int, str]) -> None:
    _cell(ws, row, label_col, "TỔNG CỘNG", bold=True, fill=TOTAL_FILL)
    for col, fmt in sum_cols.items():
        letter = get_column_letter(col)
        _formula(ws, row, col, f"=SUM({letter}{first}:{letter}{row - 1})", fmt, bold=True, fill=TOTAL_FILL)


def _sheet_thep(ws, model: str, thep: dict) -> None:
    head = _sheet_head(ws, f"THỐNG KÊ THÉP THEO TIẾT DIỆN: {model}", "m, kg, tấn (tấn = kg / 1000)",
                       "Tekla: PROFILE, MATERIAL, LENGTH, WEIGHT của từng cấu kiện")
    _headers(ws, head, ["STT", "Tiết diện", "Vật liệu", "Số lượng (cái)", "Tổng dài (m)", "Khối lượng (kg)",
                        "Khối lượng (tấn)"])
    first = row = head + 1
    for index, g in enumerate(thep.get("theo_tiet_dien", []), start=1):
        for col, value in enumerate([index, g["profile"], g["vat_lieu"], g["so_luong"], g["tong_dai_m"],
                                     g["khoi_luong_kg"]], start=1):
            _cell(ws, row, col, value, number_format="#,##0.00" if col in (5, 6) else None)
        _formula(ws, row, 7, f"=F{row}/1000", "#,##0.000")
        row += 1
    _total_row(ws, row, first, 3, {4: "#,##0", 5: "#,##0.00", 6: "#,##0.00", 7: "#,##0.000"})
    _widths(ws, [6, 22, 14, 14, 14, 16, 16])


def _sheet_cau_kien_lap(ws, model: str, lap: dict) -> None:
    head = _sheet_head(ws, f"DANH SÁCH CẤU KIỆN LẮP (ASSEMBLY): {model}", "kg, tấn",
                       "Tekla Assembly: ASSEMBLY_POS, WEIGHT; mark đúng sau khi chạy Numbering")
    _headers(ws, head, ["STT", "Mark", "Tên", "Tiết diện chính", "Vật liệu", "Số lượng",
                        "KL 1 cái (kg)", "Tổng KL (kg)", "Tổng KL (tấn)", "Ghi chú"])
    first = row = head + 1
    for index, g in enumerate(lap.get("danh_sach", []), start=1):
        for col, value in enumerate([index, g["assembly_pos"], g["ten"], g["profile_chinh"], g["vat_lieu_chinh"],
                                     g["so_luong"], g["khoi_luong_1_kg"], g["tong_kg"]], start=1):
            _cell(ws, row, col, value, number_format="#,##0.00" if col in (7, 8) else None)
        _formula(ws, row, 9, f"=H{row}/1000", "#,##0.000")
        _cell(ws, row, 10, g.get("canh_bao", ""))
        row += 1
    _total_row(ws, row, first, 5, {6: "#,##0", 8: "#,##0.00", 9: "#,##0.000"})
    _widths(ws, [6, 12, 18, 18, 12, 10, 14, 14, 14, 50])


def _sheet_be_tong(ws, model: str, be_tong: dict) -> None:
    head = _sheet_head(ws, f"THỐNG KÊ BÊ TÔNG: {model}", "m³ (Tekla trả mm³, đã chia 10^9)",
                       "Tekla: VOLUME (đã trừ lỗ, vết cắt), MATERIAL")
    _headers(ws, head, ["STT", "Loại cấu kiện", "Cấp bê tông (vật liệu Tekla)", "Số lượng (cái)", "Thể tích (m³)"])
    first = row = head + 1
    for index, g in enumerate(be_tong.get("theo_loai_va_cap", []), start=1):
        for col, value in enumerate([index, g["loai_cau_kien"], g["cap_be_tong"], g["so_luong"], g["the_tich_m3"]],
                                    start=1):
            _cell(ws, row, col, value, number_format="#,##0.000" if col == 5 else None)
        row += 1
    _total_row(ws, row, first, 3, {4: "#,##0", 5: "#,##0.000"})
    _widths(ws, [6, 22, 26, 14, 14])


def write_workbook(folder: Path, status: dict, thep: dict, be_tong: dict, lap: dict,
                   bo_loc: str = "") -> Path:
    model = status.get("ten_mo_hinh") or "mo-hinh"
    wb = Workbook()
    _sheet_khoi_luong(wb.active, model, thep, be_tong)
    wb.active.title = "KhoiLuong"
    _sheet_thep(wb.create_sheet("Thep_TietDien"), model, thep)
    _sheet_cau_kien_lap(wb.create_sheet("CauKienLap"), model, lap)
    _sheet_be_tong(wb.create_sheet("BeTong"), model, be_tong)

    source = wb.create_sheet("Nguon")
    _headers(source, 1, ["Mục", "Nội dung"])
    notes = [
        ["Mô hình", model],
        ["Đường dẫn mô hình", status.get("duong_dan") or ""],
        ["Phiên bản Tekla", status.get("phien_ban_tekla") or ""],
        ["Thời điểm trích", datetime.now().strftime("%d/%m/%Y %H:%M")],
        ["Công cụ", "vn-tekla-mcp qua Tekla Open API (chỉ đọc mô hình)"],
        ["Bộ lọc", bo_loc or "Toàn bộ mô hình"],
        ["Đơn vị", "Tekla trả mm, mm³, kg; đã đổi sang m, m³, tấn. Tổng tính trên số đầy đủ."],
        ["Phân loại vật liệu", "Theo MATERIAL_TYPE của Tekla; trống thì theo tên vật liệu (S275, SS400, C25/30...)"],
        ["Thép thiếu WEIGHT", str((thep.get("thieu_khoi_luong") or {}).get("so_cau_kien", 0))],
        ["Bê tông thiếu VOLUME", str((be_tong.get("thieu_the_tich") or {}).get("so_cau_kien", 0))],
        ["Lưu ý", "Khối lượng thép chưa gồm bu lông, mối hàn, sơn. Mark cấu kiện lắp chỉ đúng sau khi chạy "
                  "Numbering. Đối chiếu bản vẽ trước khi dùng cho hợp đồng."],
    ]
    for r, (key, value) in enumerate(notes, start=2):
        _cell(source, r, 1, key, bold=True)
        _cell(source, r, 2, value)
    _widths(source, [24, 100])

    wb.calculation.fullCalcOnLoad = True
    path = next_file(folder, model)
    wb.save(path)
    return path
