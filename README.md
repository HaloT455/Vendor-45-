# ALice vendor nền new.dat — S8+ Exynos8895 / Android 16

Nguồn hợp nhất hiện tại: [work/s8plus-newdat-unified-20261126](https://github.com/HaloT455/Vendor-45-/tree/work/s8plus-newdat-unified-20261126), commit [23f89db6](https://github.com/HaloT455/Vendor-45-/commit/23f89db645143d37a644deb237f8670136ad141d).

[CI tạo ALice_vendor.img](https://github.com/HaloT455/Vendor-45-/actions/runs/45852326144) đã thành công. Mục tiêu lấy vendor.new.dat.br làm nền, giữ nguyên toàn bộ native camera/RIL của nền và ghép cấu hình camera, LED, keylayout và zram EGO. Có 1.382 mục; metadata, nội dung và SELinux xattr được đối chiếu sau khi build lại. Dual SIM tạm hoãn.

[Hướng dẫn tái tạo và phạm vi kiểm chứng](https://github.com/HaloT455/Vendor-45-/blob/work/s8plus-newdat-unified-20261126/docs/ALICE_S8PLUS_NEWDAT_20261126.md). [Kernel/boot ghép đôi](https://github.com/HaloT455/dream2lte-45/tree/alice-unified). Chưa kiểm tra khởi động/camera/LED trên máy thật.

---

# ALICE Vendor Test7 — Galaxy S8+ / Exynos 8895

Đã import toàn bộ cây vendor và metadata từ ảnh/ZIP đã đối chiếu.

- [Nhánh chuẩn baseline/test7](https://github.com/HaloT455/Vendor-45-/tree/baseline/test7): giữ nguyên để đối chiếu.
- [Nhánh sửa/build work/camera-sim](https://github.com/HaloT455/Vendor-45-/tree/work/camera-sim): làm việc từ cùng commit gốc.
- Commit gốc: d5748652ddf1eb4cdc18d2f51cbbde8f6fd16170.
- 1.158 file, 187 symlink; metadata đủ 1.429 inode.
- Build lại offline cho ảnh trùng SHA-256: 4368eefcc7c4a8d7dc7b1d61e2116a80daef31f10a134d2853f7c63259224437.

Hướng dẫn build nằm trong README của hai nhánh. main chỉ là trang dẫn tới bộ nguồn chuẩn, không phải một vendor khác.
