# vn-tekla-mcp

Bộ công cụ tiếng Việt để dùng **Claude** (hoặc AI khác hỗ trợ MCP) đọc mô hình **Tekla Structures** đang mở: đếm cấu kiện, thống kê thép theo tiết diện, bê tông theo cấp, danh sách cấu kiện lắp, rà thuộc tính thiếu, xuất Excel theo cách trình bày quen dùng ở Việt Nam.

| Phần | Làm gì | Chạy bằng |
|---|---|---|
| **MCP vn-tekla-mcp** | 10 công cụ: 8 công cụ chỉ đọc, 1 công cụ ghi file Excel, 1 công cụ đặt thuộc tính có khóa ghi | Tekla Open API (.NET) gọi từ Python qua pythonnet |
| **Skill `thong-ke-tekla`** | Hướng dẫn Claude gọi công cụ đúng thứ tự, ghi nguồn, không bịa số, chạy thử trước khi sửa | Claude Code |

Dành cho kỹ sư kết cấu thép, bê tông và chi tiết gia công: hỏi bằng tiếng Việt, nhận số liệu có đơn vị và nguồn rõ ràng.

> **Trạng thái: bản thử 0.1.0, chưa chạy thử trên Tekla Structures thật.** Mã nguồn được viết theo tài liệu Tekla Open API chính thức và kiểm thử bằng mô hình giả lập. Hãy thử trên bản sao mô hình trước. Gặp lỗi xin mở [Issue](https://github.com/andyluu98/vn-tekla-mcp/issues).

---

## Mục lục

1. [Cách hoạt động](#1-cách-hoạt-động)
2. [Yêu cầu](#2-yêu-cầu)
3. [Cài đặt](#3-cài-đặt)
4. [Câu lệnh mẫu cho học viên](#4-câu-lệnh-mẫu-cho-học-viên)
5. [Danh sách công cụ](#5-danh-sách-công-cụ)
6. [An toàn và dữ liệu](#6-an-toàn-và-dữ-liệu)
7. [Xử lý lỗi](#7-xử-lý-lỗi)
8. [Gỡ cài đặt](#8-gỡ-cài-đặt)
9. [Phát triển](#9-phát-triển)
10. [Nguồn tham khảo và giấy phép](#10-nguồn-tham-khảo-và-giấy-phép)

---

## 1. Cách hoạt động

```text
        Claude Code / Claude Desktop / Cursor ...
                        │  (MCP qua stdio)
                        ▼
                  vn-tekla-mcp (Python)
                        │  tekla_api.py: tìm thư mục bin của Tekla, nạp DLL bằng pythonnet
                        ▼
   Tekla.Structures.dll + Tekla.Structures.Model.dll (Open API, .NET Framework)
                        │
                        ▼
            Tekla Structures đang mở mô hình (cùng máy, cùng tài khoản Windows)
```

- vn-tekla-mcp không mở cổng mạng. Open API là thư viện .NET kết nối tới tiến trình Tekla đang chạy trên cùng máy.
- AI chỉ gọi được 10 công cụ cố định. Không có công cụ chạy code tùy ý.
- Số liệu Tekla trả về theo mm, mm³, kg; công cụ đổi sang m, m³, tấn, tính tổng trên số đầy đủ, chỉ làm tròn khi hiển thị (kg 2 chữ số, tấn 3, m 2, m³ 3).
- Thép, bê tông được phân loại theo thuộc tính báo cáo `MATERIAL_TYPE` (STEEL, CONCRETE...). Thiếu thì dựa vào tên vật liệu (S275, SS400, CT3, C25/30, B20...) và công cụ báo rõ là phân loại theo tên.

## 2. Yêu cầu

| Thứ | Ghi chú |
|---|---|
| Windows 10 hoặc 11, 64-bit | Tekla Structures và Open API chỉ chạy trên Windows |
| Tekla Structures | Bản hỗ trợ: **[Cần xác nhận lại]**. Mã nguồn tra theo tài liệu Open API bản 2024, 2025, 2026; chưa chạy thử trên bản nào |
| .NET Framework 4.8 | Thường đã có sẵn khi cài Tekla |
| uv | Trình cài gói Python, xem [hướng dẫn cài uv](https://docs.astral.sh/uv/getting-started/installation/) |
| Python 3.12 (uv tự tải) | pythonnet cần bản Python nó hỗ trợ; lệnh cài bên dưới đã ghi `--python 3.12` |
| pythonnet 3 | Cài kèm bằng `--with pythonnet` trong lệnh cài |
| Claude Code | Hoặc Claude Desktop, Cursor, VS Code |

Tekla phải **đang mở một mô hình** khi hỏi. MCP tự tìm thư mục cài theo thứ tự: biến `VN_TEKLA_MCP_BIN`, tiến trình `TeklaStructures.exe` đang chạy, thư mục `C:\Program Files\Tekla Structures\<phiên bản>\bin` mới nhất.

## 3. Cài đặt

### 3.1. Cách nhanh: nhờ Claude cài

Mở Claude Code và dán:

```text
Cài vn-tekla-mcp cho tôi theo README ở https://github.com/andyluu98/vn-tekla-mcp, mục 3.2.
Kiểm tra máy đã có uv chưa; thiếu thì hướng dẫn tôi từng bước vì tôi không rành terminal.
Cài cả skill thong-ke-tekla. Làm xong nhắc tôi mở Tekla, mở mô hình, khởi động lại Claude Code rồi kiểm tra kết nối.
```

### 3.2. Cách tự làm

Các lệnh chạy trong **PowerShell** (bấm Start, gõ PowerShell).

**Bước 1. Cài uv** (bỏ qua nếu đã có):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Mở cửa sổ PowerShell mới rồi kiểm tra: `uv --version`.

**Bước 2. Đăng ký MCP vào Claude Code:**

```powershell
claude mcp add vn-tekla -s user '--' uvx --python 3.12 --with pythonnet --from git+https://github.com/andyluu98/vn-tekla-mcp vn-tekla-mcp
```

Trên PowerShell phải để `'--'` trong ngoặc đơn; trên cmd hoặc bash viết `--` không cần ngoặc.

Với **Claude Desktop**, thêm vào `claude_desktop_config.json` (menu Settings, Developer, Edit Config):

```json
{
  "mcpServers": {
    "vn-tekla": {
      "command": "uvx",
      "args": ["--python", "3.12", "--with", "pythonnet",
               "--from", "git+https://github.com/andyluu98/vn-tekla-mcp", "vn-tekla-mcp"]
    }
  }
}
```

Tekla cài ở thư mục khác thường thì thêm biến môi trường trỏ tới thư mục `bin`:

```json
"env": { "VN_TEKLA_MCP_BIN": "D:\\Tekla Structures\\2024.0\\bin" }
```

**Bước 3. Cài skill `thong-ke-tekla`** cho Claude Code:

```powershell
uvx --from git+https://github.com/andyluu98/vn-tekla-mcp vn-tekla-mcp cai-skill
```

Skill được chép vào `%USERPROFILE%\.claude\skills\thong-ke-tekla`. Đã có bản cũ khác nội dung thì bản cũ được **chuyển** vào `Documents\vn-tekla-mcp\_backup`, không bị xóa.

**Bước 4. Mở Tekla Structures, mở một mô hình, khởi động lại Claude Code.** Kiểm tra:

```powershell
claude mcp list
```

Thấy `vn-tekla` là xong. Mở cuộc trò chuyện mới và hỏi: *"Kiểm tra kết nối Tekla"*.

## 4. Câu lệnh mẫu cho học viên

```text
Kiểm tra kết nối Tekla, cho tôi biết mô hình đang mở tên gì, có mấy pha, bao nhiêu cấu kiện thép và bê tông.
```

```text
Thống kê thép toàn bộ mô hình theo tiết diện: số lượng, tổng chiều dài (m), khối lượng (kg và tấn).
Ghi rõ nguồn số liệu, nói rõ khối lượng đã gồm bu lông, mối hàn chưa.
```

```text
Pha 2 có bao nhiêu tấn thép? Chia theo cấu kiện lắp (mark). Mark nào có khối lượng không đồng đều thì báo tôi.
```

```text
Thống kê bê tông theo loại cấu kiện (móng, cột, dầm, sàn) và cấp bê tông, đơn vị m³.
```

```text
Tôi đang chọn mấy cấu kiện trong Tekla. Cho tôi biết đó là gì, tiết diện, vật liệu và tổng khối lượng.
```

```text
Rà mô hình: cấu kiện nào thiếu tên, chưa gán vật liệu, còn tên mặc định BEAM/COLUMN, tiết diện không có trong catalog.
Liệt kê id để tôi tìm lại.
```

```text
Xuất bảng thống kê thép, bê tông, cấu kiện lắp ra Excel vào D:\DuAn\NhaXuong\ThongKe.
```

```text
Chạy thử: đặt pha 2 cho tất cả cột HEA300. Cho tôi xem danh sách trước, tôi đồng ý thì mới ghi.
```

## 5. Danh sách công cụ

| Công cụ | Việc | Sửa mô hình? |
|---|---|---|
| `kiem_tra_ket_noi` | Tekla có mở mô hình không, tên mô hình, đường dẫn, phiên bản, thư mục bin, có pythonnet chưa | Không |
| `thong_tin_mo_hinh` | Tên mô hình, phiên bản, các pha, số cấu kiện thép, bê tông, khác, số cấu kiện lắp | Không |
| `dem_cau_kien` | Đếm cấu kiện theo loại, tiết diện, vật liệu, pha, tên, class; lọc theo tên, tiết diện, vật liệu, pha, loại | Không |
| `thong_ke_thep` | Khối lượng thép (kg, tấn) theo tiết diện, vật liệu, cấu kiện lắp; tổng chiều dài (m) | Không |
| `thong_ke_be_tong` | Thể tích bê tông (m³) theo loại cấu kiện và cấp bê tông | Không |
| `danh_sach_cau_kien_lap` | Cấu kiện lắp theo mark: số lượng, khối lượng 1 cái, tổng (kg, tấn) | Không |
| `cau_kien_dang_chon` | Đối tượng đang chọn trong Tekla: loại, tiết diện, vật liệu, pha, khối lượng | Không |
| `kiem_tra_thuoc_tinh` | Cấu kiện thiếu tên, tên mặc định, thiếu vật liệu, thiếu tiết diện, tiết diện lạ, không đọc được pha | Không |
| `xuat_excel` | Ghi file Excel: sheet KhoiLuong, Thep_TietDien, CauKienLap, BeTong, Nguon | Không (chỉ ghi file) |
| `dat_thuoc_tinh` | Đặt tên, class, finish hoặc pha cho tối đa 500 cấu kiện theo bộ lọc. Mặc định **chỉ chạy thử** | Có, khi `dry_run=False` và `xac_nhan=True` |

**Thuộc tính Tekla được đọc:** `Name`, `Profile.ProfileString`, `Material.MaterialString`, `Class`, `Finish`, loại dầm `Beam.Type`, pha (`GetPhase`), cấu kiện lắp (`GetAssembly`) và các thuộc tính báo cáo `WEIGHT`, `VOLUME`, `LENGTH`, `MATERIAL_TYPE`, `ASSEMBLY_POS`, `PART_POS`, `PROFILE`, `MATERIAL`.

**File Excel:**

- Lưu vào thư mục bạn chọn, hoặc `Documents\vn-tekla-mcp`. Tên `01_thong-ke-tekla-<ten-mo-hinh>.xlsx`, số tăng dần, **không bao giờ ghi đè**.
- Chữ Times New Roman; mỗi sheet có dòng tiêu đề, dòng đơn vị, dòng nguồn.
- Sheet `KhoiLuong`: STT, Mã hiệu, Tên công việc, Đơn vị, Diễn giải, KL thiết kế, Hao hụt (%), KL hao hụt, KL mua, Nguồn. Mã hiệu ghi `[Chờ bổ sung]`, Hao hụt (%) để trống tô vàng cho kỹ sư điền, KL hao hụt và KL mua là công thức. Không có đơn giá.
- Sheet chi tiết có cột tấn bằng công thức `=kg/1000` và dòng TỔNG CỘNG bằng `=SUM(...)`.
- Sheet `Nguon`: mô hình, đường dẫn, phiên bản Tekla, thời điểm trích, bộ lọc, các lưu ý.
- Khối lượng thép chưa gồm bu lông, mối hàn, sơn. Mark cấu kiện lắp chỉ đúng sau khi chạy Numbering. Luôn đối chiếu bản vẽ trước khi dùng cho hợp đồng.

## 6. An toàn và dữ liệu

- **Khóa ghi.** Chỉ `dat_thuoc_tinh` sửa mô hình. Mặc định `dry_run=True`: chỉ liệt kê cấu kiện sẽ đổi, giá trị cũ và mới. Ghi thật cần cả `dry_run=False` và `xac_nhan=True`, phải có ít nhất một bộ lọc, tối đa 500 cấu kiện. Ghi xong công cụ gọi `CommitChanges` một lần rồi đọc lại từng cấu kiện, báo số cấu kiện đúng, sai và giá trị cũ để ghi lại nếu cần.
- **Chỉ đổi 4 trường:** tên, class, finish, pha (pha phải có sẵn trong mô hình). Không đổi tiết diện, vật liệu, hình học.
- **Tham số AI truyền vào đều bị kiểm:** id là số nguyên dương; chuỗi tối đa 120 ký tự, không ký tự điều khiển; đường dẫn Excel phải tuyệt đối, không phải đường dẫn mạng.
- **Tên lấy từ mô hình không bao giờ được ghi thành công thức trong Excel.**
- **Không mở cổng mạng.** Mọi lệnh Tekla chạy trên một luồng riêng trong tiến trình MCP.
- **Dữ liệu mô hình đi ra ngoài máy.** Những gì công cụ trả về (tên cấu kiện, tiết diện, khối lượng...) được gửi tới nhà cung cấp mô hình AI bạn đang dùng. Kiểm tra quy định bảo mật của dự án trước khi dùng với hồ sơ khách.
- Làm trên bản sao mô hình khi mới dùng. Undo trong Tekla với thay đổi qua Open API: [Cần xác nhận lại].

## 7. Xử lý lỗi

| Lỗi | Nghĩa | Cách xử lý |
|---|---|---|
| `khong_tim_thay_tekla` | Không thấy Tekla đang chạy hoặc thư mục cài | Mở Tekla và một mô hình; cài ở thư mục khác thì đặt `VN_TEKLA_MCP_BIN` |
| `bien_moi_truong_sai` | `VN_TEKLA_MCP_BIN` không trỏ đúng thư mục bin | Trỏ tới thư mục có `Tekla.Structures.Model.dll` |
| `nhieu_phien_ban_tekla` | Đang mở nhiều phiên bản Tekla khác nhau | Đóng bớt, hoặc đặt `VN_TEKLA_MCP_BIN` |
| `chua_cai_pythonnet` | Thiếu pythonnet | Đăng ký lại MCP với `--with pythonnet` (bước 2) |
| `khong_nap_duoc_net`, `khong_nap_duoc_dll`, `thieu_dll` | Không nạp được .NET hoặc DLL của Tekla | Dùng Python 64-bit 3.12, cài .NET Framework 4.8, kiểm tra bản cài Tekla |
| `tekla_chua_mo`, `chua_mo_mo_hinh` | Tekla chưa chạy hoặc chưa mở mô hình | Mở mô hình rồi hỏi lại |
| `khong_phai_windows` | Chạy trên macOS, Linux | Tekla chỉ chạy trên Windows |
| `pha_khong_ton_tai` | Đặt pha chưa có | Tạo pha trong Phase Manager của Tekla |
| `qua_nhieu_cau_kien` | Bộ lọc khớp quá 500 cấu kiện | Thu hẹp bộ lọc |
| `dau_vao_khong_hop_le` | Tham số truyền vào sai | Xem `thong_bao` |
| Có mục `thieu_khoi_luong`, `thieu_the_tich` | Tekla không trả WEIGHT, VOLUME cho một số cấu kiện | Kiểm tra vật liệu, tiết diện của các id được liệt kê |

## 8. Gỡ cài đặt

```powershell
claude mcp remove vn-tekla -s user
```

Skill nằm ở `%USERPROFILE%\.claude\skills\thong-ke-tekla`; muốn bỏ thì xóa thư mục này bằng tay. File Excel đã xuất vẫn giữ nguyên.

## 9. Phát triển

```powershell
git clone https://github.com/andyluu98/vn-tekla-mcp
cd vn-tekla-mcp
uv sync
uv run pytest
```

| Thư mục, file | Nội dung |
|---|---|
| `src/vn_tekla_mcp/server.py` | MCP server và 10 công cụ |
| `src/vn_tekla_mcp/tekla_api.py` | Phần duy nhất chạm vào Tekla: tìm thư mục bin, nạp DLL bằng pythonnet (nạp trễ), đọc, ghi |
| `src/vn_tekla_mcp/tong_hop.py` | Tổng hợp thuần Python: lọc, đếm, thống kê thép, bê tông, cấu kiện lắp, rà thuộc tính |
| `src/vn_tekla_mcp/excel.py` | Xuất Excel bằng openpyxl |
| `src/vn_tekla_mcp/cai_skill.py` | Lệnh `vn-tekla-mcp cai-skill` |
| `skills/thong-ke-tekla/SKILL.md` | Skill tiếng Việt (được đóng vào gói khi build) |
| `tests/fake_tekla.py` | Tekla giả lập: nhà thép 1 nhịp 12 m, 3 bước cột 6 m, móng đơn và sàn nền bê tông |

Kiểm thử không cần Tekla, không cần pythonnet: `conftest.py` thay backend thật bằng `FakeTekla` qua `tekla_api.set_backend`. Số liệu trong mô hình giả lập chỉ để minh họa, không phải số tra catalog.

**Điểm cần xác nhận khi chạy trên Tekla thật** (đánh dấu `[Cần xác nhận lại]` trong mã):

1. Phiên bản Tekla chạy được; đường dẫn `C:\Program Files\Tekla Structures\<phiên bản>\bin` và thư mục `Net48Runtime`.
2. pythonnet chọn đúng overload `GetReportProperty(string, ref double|int|string)` theo kiểu giá trị giữ chỗ và trả về bộ `(kết quả, giá trị)`.
3. Đơn vị `WEIGHT` qua Open API là kg.
4. Tên các giá trị `Beam.Type` (COLUMN, BEAM, PANEL, SLAB, PAD_FOOTING, STRIP_FOOTING) và `ModelObject.ModelObjectEnum` (BEAM, POLYBEAM, CONTOURPLATE, ASSEMBLY; BENT_PLATE, LOFTED_PLATE chỉ có ở bản mới, thiếu thì bỏ qua).
5. `GetPhase(out Phase)` gọi từ pythonnet; `SetPhase` có cần `Modify` trước `CommitChanges` không.
6. `Tekla.Structures.Model.UI.ModelObjectSelector` gọi được từ tiến trình ngoài Tekla trên luồng riêng.
7. Undo trong Tekla với thay đổi qua Open API.

## 10. Nguồn tham khảo và giấy phép

vn-tekla-mcp là dự án độc lập, không thuộc Trimble. Tekla Structures và Tekla Open API là sản phẩm của Trimble; dự án chỉ nạp DLL Open API có sẵn trong bản cài Tekla trên máy người dùng, không phân phối lại DLL nào.

**Tài liệu Tekla Open API chính thức** (developer.tekla.com, tra ngày 08/12/2026):

- `ModelObject.GetReportProperty` (3 overload double, int, string): https://developer.tekla.com/doc/tekla-structures/2026/get-report-property-method-72005
- `ModelObject.GetAllReportProperties`: https://developer.tekla.com/doc/tekla-structures/2026/get-all-report-properties-method-71992
- Các phương thức của `ModelObject` (GetPhase, SetPhase, Modify, GetReportProperty...): https://developer.tekla.com/doc/tekla-structures/2026/model-object-methods-71988
- `ModelObjectSelector.GetAllObjectsWithType(ModelObject.ModelObjectEnum)`: https://developer.tekla.com/doc/tekla-structures/2026/get-all-objects-type-method-model-object-model-object-enum-72044
- `ModelObjectEnumerator` (AutoFetch, MoveNext, Current): https://developer.tekla.com/doc/tekla-structures/2025/model-object-enumerator-class-53031
- `Tekla.Structures.Model.UI.ModelObjectSelector.GetSelectedObjects`: https://developer.tekla.com/doc/tekla-structures/2026/get-selected-objects-method-73447
- `Model.GetInfo`, `ModelInfo.ModelName`, `ModelInfo.ModelPath`: https://developer.tekla.com/doc/tekla-structures/2026/get-info-method-71955, https://developer.tekla.com/doc/tekla-structures/2026/model-info-properties-71977
- `Model.GetConnectionStatus`: https://developer.tekla.com/doc/tekla-structures/2026/get-connection-status-method-71952
- `Model.CommitChanges`: https://developer.tekla.com/doc/tekla-structures/2026/commit-changes-method-71946
- `Model.GetPhases`: https://developer.tekla.com/doc/tekla-structures/2026/get-phases-method-71957; `ModelObject.GetPhase`: https://developer.tekla.com/doc/tekla-structures/2025/get-phase-method-53007; `ModelObject.SetPhase`: https://developer.tekla.com/doc/tekla-structures/2025/set-phase-method-53024
- `TeklaStructuresInfo.GetCurrentProgramVersion`: https://developer.tekla.com/doc/tekla-structures/2024/get-current-program-version-method-20486
- `Part` (Profile, Material, Class, Finish, Name): https://developer.tekla.com/doc/tekla-structures/2026/part-class-72092, https://developer.tekla.com/doc/tekla-structures/2026/part-properties-72094
- `Part.GetAssembly`: https://developer.tekla.com/doc/tekla-structures/2026/get-assembly-method-72109; `Assembly.GetMainPart`: https://developer.tekla.com/doc/tekla-structures/2025/get-main-part-method-51809; `Assembly.GetSecondaries`: https://developer.tekla.com/doc/tekla-structures/2025/get-secondaries-method-51810
- `Operation.CreateReportFromAll` (đã tra, bản 0.1.0 chưa dùng vì chạy bất đồng bộ và phụ thuộc mẫu báo cáo trên máy): https://developer.tekla.com/doc/tekla-structures/2026/create-report-all-method-73239

**Thuộc tính báo cáo (template attributes)**, Tekla Structures help (help.trimble.com, tra ngày 08/12/2026):

- `VOLUME` (mặc định mm³, đã trừ lỗ và vết cắt): https://help.trimble.com/doc/tekla-structures/2025/volume
- `WEIGHT` (cấu kiện lắp là tổng khối lượng các part): https://help.trimble.com/doc/tekla-structures/2025/weight
- `ASSEMBLY_POS`: https://help.trimble.com/doc/tekla-structures/2025/assembly_pos
- `MATERIAL_TYPE` (STEEL, CONCRETE, TIMBER, MISCELLANEOUS): https://help.trimble.com/doc/tekla-structures/2025/material_type

**Repo tham khảo cấu trúc** (chỉ đọc qua GitHub API, không clone, không chép code):

- [TopNetizen/esab](https://github.com/TopNetizen/esab) (MIT), phần adapter Tekla: tham khảo cách tìm thư mục bin của Tekla theo tiến trình đang chạy và cách nạp DLL bằng pythonnet. Mã trong repo này viết lại từ đầu.
- [andyluu98/vn-revit-mcp](https://github.com/andyluu98/vn-revit-mcp): khung README, cách xuất Excel, lệnh cài skill.

**Giấy phép:** [MIT](LICENSE), Copyright (c) 2026 Andy Luu.
