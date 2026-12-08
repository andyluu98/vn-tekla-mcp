import asyncio
import json

import openpyxl
import pytest

from vn_tekla_mcp import excel, tekla_api
from vn_tekla_mcp.server import mcp

EXPECTED_TOOLS = {
    "kiem_tra_ket_noi", "thong_tin_mo_hinh", "dem_cau_kien", "thong_ke_thep", "thong_ke_be_tong",
    "danh_sach_cau_kien_lap", "cau_kien_dang_chon", "kiem_tra_thuoc_tinh", "xuat_excel", "dat_thuoc_tinh",
}
STEEL_KG = 8 * 618.1 + 8 * 25.12 + 4 * 795.6 + 6 * 134.4 + 2 * 62.62
STEEL_MM = 8 * 7000 + 8 * 400 + 4 * 12000 + 6 * 6000 + 2 * 8485


def call(name, **arguments):
    result = asyncio.run(mcp.call_tool(name, arguments))
    if getattr(result, "structuredContent", None) is not None:
        data = result.structuredContent
        return data.get("result", data) if set(data) == {"result"} else data
    return json.loads(result.content[0].text)


def test_tool_list_and_annotations():
    tools = {tool.name: tool for tool in asyncio.run(mcp.list_tools())}
    assert set(tools) == EXPECTED_TOOLS
    assert tools["dat_thuoc_tinh"].annotations.destructive_hint is True
    assert tools["xuat_excel"].annotations.read_only_hint is False
    for name in EXPECTED_TOOLS - {"dat_thuoc_tinh", "xuat_excel"}:
        assert tools[name].annotations.read_only_hint is True, name
    for tool in tools.values():
        assert tool.description
        assert "—" not in tool.description and "–" not in tool.description


def test_connection_ok(fake):
    data = call("kiem_tra_ket_noi")
    assert data["ket_noi"] is True
    assert data["ten_mo_hinh"] == "Nha thep mau 12x18"
    assert data["phien_ban_tekla"] == "2024.0"


def test_connection_reports_vietnamese_hint_when_tekla_closed(fake):
    fake.connected = False
    data = call("kiem_tra_ket_noi")
    assert data["ket_noi"] is False
    assert data["loi"] == "tekla_chua_mo"
    assert "Mở Tekla" in data["goi_y"]


def test_model_info(fake):
    data = call("thong_tin_mo_hinh")
    assert data["so_cau_kien"] == 38
    assert data["theo_nhom_vat_lieu"] == {"thep": 28, "be_tong": 9, "go": 0, "khac": 1}
    assert data["so_cau_kien_lap"] == 30
    assert [p["so"] for p in data["pha"]] == [1, 2]


def test_count_by_type_and_filter(fake):
    data = call("dem_cau_kien", theo="loai")
    groups = {g["nhom"]: g["so_luong"] for g in data["nhom"]}
    assert groups["Cột"] == 8
    assert groups["Móng đơn"] == 8
    assert groups["Sàn, tấm bê tông"] == 1
    assert call("dem_cau_kien", theo="profile", loc_loai="cot")["tong_so_cau_kien"] == 8
    phase2 = call("dem_cau_kien", theo="pha", loc_pha=2)
    assert phase2["nhom"] == [{"nhom": "2: Giai doan 2", "so_luong": 2}]


def test_count_rejects_bad_group(fake):
    assert call("dem_cau_kien", theo="DROP")["loi"] == "dau_vao_khong_hop_le"


def test_steel_totals_full_precision(fake):
    data = call("thong_ke_thep")
    assert data["tong"]["so_cau_kien"] == 28
    assert data["tong"]["khoi_luong_kg"] == round(STEEL_KG, 2)
    assert data["tong"]["khoi_luong_tan"] == round(STEEL_KG / 1000, 3)
    assert data["tong"]["tong_dai_m"] == round(STEEL_MM / 1000, 2)
    hea = next(g for g in data["theo_tiet_dien"] if g["profile"] == "HEA300")
    assert hea == {"profile": "HEA300", "vat_lieu": "S275", "so_luong": 8, "tong_dai_m": 56.0,
                   "khoi_luong_kg": round(8 * 618.1, 2), "khoi_luong_tan": round(8 * 618.1 / 1000, 3)}
    c1 = next(g for g in data["theo_cau_kien_lap"] if g["assembly_pos"] == "C1")
    assert c1["so_cau_kien"] == 16
    assert "don_vi" in data and data["mo_hinh"] == "Nha thep mau 12x18"


def test_steel_filter_by_phase(fake):
    data = call("thong_ke_thep", loc_pha=2)
    assert data["tong"]["so_cau_kien"] == 2
    assert data["bo_loc"] == "pha = 2"


def test_concrete_volume_by_type_and_grade(fake):
    data = call("thong_ke_be_tong")
    assert data["tong"]["the_tich_m3"] == round(8 * 1.35 + 32.4, 3)
    footing = next(g for g in data["theo_loai_va_cap"] if g["loai_cau_kien"] == "Móng đơn")
    assert footing["cap_be_tong"] == "C25/30" and footing["so_luong"] == 8 and footing["the_tich_m3"] == 10.8
    grades = {g["cap_be_tong"]: g["the_tich_m3"] for g in data["theo_cap"]}
    assert grades == {"C25/30": 10.8, "C30/37": 32.4}


def test_assembly_list_steel_only(fake):
    data = call("danh_sach_cau_kien_lap")
    marks = {g["assembly_pos"]: g for g in data["danh_sach"]}
    assert set(marks) == {"B1", "B2", "C1", "X1"}
    assert marks["C1"]["so_luong"] == 8
    assert marks["C1"]["khoi_luong_1_kg"] == round(618.1 + 25.12, 2)
    assert data["tong"]["khoi_luong_kg"] == round(STEEL_KG, 2)
    all_marks = call("danh_sach_cau_kien_lap", chi_thep=False)
    assert all_marks["tong"]["so_cau_kien_lap"] == 30
    assert "canh_bao" in next(g for g in all_marks["danh_sach"] if g["assembly_pos"] == "(chưa đánh số)")


def test_assembly_list_limit(fake):
    data = call("danh_sach_cau_kien_lap", gioi_han=2)
    assert len(data["danh_sach"]) == 2 and data["bi_cat_bot"] is True
    assert call("danh_sach_cau_kien_lap", gioi_han=0)["loi"] == "dau_vao_khong_hop_le"


def test_selected_objects(fake):
    ids = [p["id"] for p in fake.parts() if p["profile"] == "IPE400"][:2]
    fake.selection = ids + [9999]
    data = call("cau_kien_dang_chon")
    assert data["so_doi_tuong"] == 3 and data["so_cau_kien"] == 2
    assert data["tong_khoi_luong_kg"] == round(2 * 795.6, 2)
    first = data["chi_tiet"][0]
    assert first["chieu_dai_m"] == 12.0 and first["loai"] == "Dầm" and first["assembly_pos"] == "B1"
    assert data["chi_tiet"][2]["kieu_doi_tuong"] == "BoltArray"


def test_selected_nothing(fake):
    data = call("cau_kien_dang_chon")
    assert data["so_doi_tuong"] == 0 and "goi_y" in data


def test_property_check(fake):
    data = call("kiem_tra_thuoc_tinh")
    issues = {i["ma"]: i for i in data["van_de"]}
    assert issues["thieu_ten"]["so_luong"] == 1
    assert issues["profile_khong_co_trong_catalog"]["so_luong"] == 1
    assert data["profile_la"] == ["L70X7X"]
    assert issues["thieu_vat_lieu"]["so_luong"] == 1
    assert issues["ten_mac_dinh"]["so_luong"] == 1  # "PLATE"
    assert data["dat"] is False


def test_write_defaults_to_dry_run(fake):
    data = call("dat_thuoc_tinh", truong="ten", gia_tri="COT THEP", loc_profile="HEA300")
    assert data["che_do"] == "chay_thu"
    assert data["so_cau_kien"] == 8
    assert data["xem_truoc"][0]["gia_tri_hien_tai"] == "COT"
    assert fake.calls == [] and fake.commits == 0


def test_write_needs_explicit_confirmation(fake):
    data = call("dat_thuoc_tinh", truong="ten", gia_tri="COT THEP", loc_profile="HEA300", dry_run=False)
    assert data["che_do"] == "chay_thu" and "xac_nhan" in data["ket_qua"]
    assert fake.commits == 0


def test_write_commits_and_reads_back(fake):
    data = call("dat_thuoc_tinh", truong="pha", gia_tri="2", loc_loai="cot", dry_run=False, xac_nhan=True)
    assert data["che_do"] == "ghi_that"
    assert data["so_cau_kien"] == 8 and data["so_dung_sau_khi_doc_lai"] == 8 and data["so_sai"] == 0
    assert fake.commits == 1
    assert call("dem_cau_kien", theo="loai", loc_pha=2)["tong_so_cau_kien"] == 10


def test_write_reports_parts_that_did_not_change(fake):
    target = next(p["id"] for p in fake.parts() if p["profile"] == "IPE200")
    fake.fail_ids = {target}
    data = call("dat_thuoc_tinh", truong="class", gia_tri="5", loc_profile="IPE200", dry_run=False, xac_nhan=True)
    assert data["so_sai"] == 1 and data["loi_chi_tiet"][0]["id"] == target


def test_write_guards(fake):
    assert call("dat_thuoc_tinh", truong="ten", gia_tri="X")["loi"] == "dau_vao_khong_hop_le"  # no filter
    assert call("dat_thuoc_tinh", truong="profile", gia_tri="X", ids=[1])["loi"] == "dau_vao_khong_hop_le"
    assert call("dat_thuoc_tinh", truong="pha", gia_tri="hai", ids=[1])["loi"] == "dau_vao_khong_hop_le"
    assert call("dat_thuoc_tinh", truong="ten", gia_tri="a\nb", ids=[1])["loi"] == "dau_vao_khong_hop_le"
    assert call("dat_thuoc_tinh", truong="ten", gia_tri="X", ids=[-1])["loi"] == "dau_vao_khong_hop_le"
    assert call("dat_thuoc_tinh", truong="ten", gia_tri="X", loc_ten="khong co")["so_cau_kien"] == 0


def test_write_unknown_phase_is_reported(fake):
    data = call("dat_thuoc_tinh", truong="pha", gia_tri="9", loc_loai="cot", dry_run=False, xac_nhan=True)
    assert data["loi"] == "pha_khong_ton_tai"


def test_excel_numbered_never_overwrites_and_has_formulas(fake, tmp_path):
    first = call("xuat_excel", thu_muc=str(tmp_path))
    second = call("xuat_excel", thu_muc=str(tmp_path))
    assert first["file"].endswith("01_thong-ke-tekla-nha-thep-mau-12x18.xlsx")
    assert second["file"].endswith("02_thong-ke-tekla-nha-thep-mau-12x18.xlsx")
    assert first["tong_thep_tan"] == round(STEEL_KG / 1000, 3)

    wb = openpyxl.load_workbook(first["file"])
    assert wb.sheetnames == ["KhoiLuong", "Thep_TietDien", "CauKienLap", "BeTong", "Nguon"]
    boq = wb["KhoiLuong"]
    assert [boq.cell(row=5, column=c).value for c in range(1, 11)] == excel.BOQ_HEADERS
    assert boq.cell(row=6, column=2).value == "[Chờ bổ sung]"
    assert boq.cell(row=6, column=7).value is None
    assert boq.cell(row=6, column=8).value.startswith("=IF(")
    assert boq.cell(row=6, column=1).font.name == "Times New Roman"
    steel = wb["Thep_TietDien"]
    last = steel.max_row
    assert steel.cell(row=last, column=3).value == "TỔNG CỘNG"
    assert steel.cell(row=last, column=6).value == f"=SUM(F6:F{last - 1})"
    assert steel.cell(row=6, column=7).value == "=F6/1000"
    assert "Đơn vị" in steel.cell(row=2, column=1).value


def test_excel_rejects_relative_and_network_folders(fake):
    assert call("xuat_excel", thu_muc="ket-qua")["loi"] == "dau_vao_khong_hop_le"
    assert call("xuat_excel", thu_muc="\\\\may-chu\\chia-se")["loi"] == "dau_vao_khong_hop_le"


def test_excel_never_writes_model_text_as_formula(tmp_path):
    evil = '=HYPERLINK("http://x","bam")'
    thep = {"theo_tiet_dien": [{"profile": evil, "vat_lieu": "S275", "so_luong": 1, "tong_dai_m": 1.0,
                                "khoi_luong_kg": 10.0, "khoi_luong_tan": 0.01}]}
    path = excel.write_workbook(tmp_path, {"ten_mo_hinh": evil}, thep, {}, {})
    wb = openpyxl.load_workbook(path)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and "HYPERLINK" in cell.value:
                    assert cell.data_type == "s"


def test_default_backend_is_lazy_and_needs_no_pythonnet():
    tekla_api.set_backend(None)
    backend = tekla_api.get_backend()
    assert isinstance(backend, tekla_api.PythonnetTekla)
    tekla_api.set_backend(None)
