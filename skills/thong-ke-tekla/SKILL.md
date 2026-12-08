---
name: thong-ke-tekla
description: Thống kê khối lượng thép, bê tông, cấu kiện lắp từ mô hình Tekla Structures đang mở qua MCP vn-tekla-mcp, rà thuộc tính thiếu, xuất Excel chuẩn Việt Nam, đặt thuộc tính có khóa ghi. Dùng khi người dùng hỏi "thống kê thép Tekla", "bao nhiêu tấn thép", "khối lượng bê tông trong Tekla", "danh sách cấu kiện lắp", "assembly list", "cấu kiện đang chọn nặng bao nhiêu", "cấu kiện nào thiếu tên, vật liệu", "xuất Excel từ Tekla", "đặt pha cho cột".
---

# Thống kê mô hình Tekla Structures

Skill này hướng dẫn dùng các công cụ của MCP `vn-tekla-mcp` cho đúng thứ tự, đúng đơn vị và không bịa số.

## 1. Luôn bắt đầu bằng kiểm tra kết nối

1. Gọi `kiem_tra_ket_noi`.
2. `ket_noi = false`: đọc `loi`, `goi_y` và hướng dẫn người dùng (mở Tekla, mở mô hình, cài pythonnet, đặt biến `VN_TEKLA_MCP_BIN`). Không đoán số liệu khi chưa kết nối.
3. `ket_noi = true`: ghi lại `ten_mo_hinh`, `phien_ban_tekla` để ghi nguồn trong câu trả lời.

## 2. Chọn công cụ theo câu hỏi

| Người dùng hỏi | Công cụ | Ghi chú |
|---|---|---|
| Mô hình có gì, có mấy pha | `thong_tin_mo_hinh` | Số cấu kiện thép, bê tông, khác; danh sách pha |
| Đếm cột, dầm, tấm; đếm theo tiết diện, vật liệu, pha | `dem_cau_kien` | `theo`: loai, profile, vat_lieu, pha, ten, class, loai_vat_lieu; lọc bằng `loc_*` |
| Bao nhiêu tấn thép, thép theo tiết diện | `thong_ke_thep` | Trả kg và tấn, tổng dài m |
| Khối lượng bê tông theo cấu kiện, theo mác | `thong_ke_be_tong` | m³; cấp bê tông là tên vật liệu trong Tekla |
| Danh sách cấu kiện lắp, mark | `danh_sach_cau_kien_lap` | Nhắc chạy Numbering trước |
| Mấy cái đang chọn nặng bao nhiêu | `cau_kien_dang_chon` | Người dùng chọn trong Tekla trước |
| Cấu kiện nào thiếu tên, vật liệu, tiết diện lạ | `kiem_tra_thuoc_tinh` | Trả id để người dùng tìm lại |
| Xuất bảng Excel | `xuat_excel` | Hỏi thư mục lưu nếu người dùng chưa nói |
| Đặt pha, tên, class, finish | `dat_thuoc_tinh` | Có khóa ghi, xem mục 4 |

## 3. Quy tắc số liệu

- Tekla lưu mm, mm³, kg. Công cụ đã đổi sang m, m³, tấn; **không đổi lại, không làm tròn lại**. Báo đúng số và đơn vị công cụ trả về.
- Mỗi con số báo cho người dùng phải kèm nguồn: tên mô hình Tekla, thuộc tính báo cáo (WEIGHT, VOLUME, LENGTH...), bộ lọc đã dùng (`bo_loc`).
- Có mục `thieu_khoi_luong`, `thieu_the_tich`, `canh_bao`, `ghi_chu_phan_loai` thì phải nói rõ cho người dùng, ghi "Cần xác nhận lại".
- Khối lượng thép **chưa gồm** bu lông, mối hàn, sơn. Không tự cộng thêm phần trăm nào.
- Không tự điền đơn giá, hao hụt, mã định mức. Chỗ thiếu ghi `[Chờ bổ sung]`.
- Mark cấu kiện lắp (ASSEMBLY_POS) chỉ đúng sau khi người dùng chạy Numbering trong Tekla. Thấy `canh_bao` "Cùng mark nhưng khối lượng khác nhau" thì nhắc chạy lại Numbering.
- Phân loại thép, bê tông dựa vào MATERIAL_TYPE của Tekla. Cấu kiện nhóm "khac" không vào thống kê thép, bê tông: báo số lượng cho người dùng.

## 4. Sửa mô hình: luôn chạy thử trước

`dat_thuoc_tinh` là công cụ duy nhất sửa mô hình.

1. Gọi với `dry_run=True` (mặc định) và một bộ lọc hẹp (ids, `loc_profile`, `loc_loai`, `loc_pha`...).
2. Đưa cho người dùng: số cấu kiện, vài dòng `xem_truoc` (giá trị hiện tại, giá trị mới).
3. Chỉ khi người dùng trả lời đồng ý rõ ràng ("đồng ý", "ghi đi") mới gọi lại cùng bộ lọc với `dry_run=False, xac_nhan=True`.
4. Đọc kết quả: `so_sai = 0` và `commit = true` mới báo "đã xong". Có `loi_chi_tiet` thì liệt kê id lỗi.
5. Đặt pha: pha phải có sẵn trong mô hình (xem `thong_tin_mo_hinh`). Không có thì hướng dẫn người dùng tạo trong Phase Manager.
6. Nhắc người dùng chạy lại Numbering sau khi đổi tên hoặc pha.

Không bao giờ tự đặt `xac_nhan=True` khi người dùng chưa đồng ý ở lượt trả lời ngay trước đó.

## 5. Mẫu trả lời

```text
Mô hình "Nha thep mau 12x18" (Tekla 2024.0), toàn bộ mô hình:
- Thép: 28 cấu kiện, tổng 9,260 tấn (9.259,80 kg), dài 160,17 m. Nguồn: WEIGHT, LENGTH.
- Nhiều nhất: HEA300 S275, 8 cái, 4,945 tấn.
- Chưa gồm bu lông, mối hàn, sơn. Hao hụt [Chờ bổ sung].
```

Số trong mẫu lấy từ mô hình giả lập dùng để kiểm thử, không phải công trình thật.
