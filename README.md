# CapCut Wedding Edit — Antigravity Plugin (`wedding-edit`)

Bộ plugin **4 skill dựng phim cưới toàn trình cho CapCut Desktop** (macOS & Windows) trên Antigravity:

1. **`learning-edit-style`** — Kiểm tra môi trường máy (CapCut, FFmpeg, Whisper), học phong cách dựng riêng từ 1 đám cưới mẫu, lưu vào `~/.gemini/config/wedding-edit-style.md` và test độ chính xác (blind test).
2. **`culling-wedding-footage`** — Chọn lọc (cull) footage thô theo từng phần trong ngày (`Morning`/`Reception`/`Evening` hoặc `Sáng`/`Tiệc`/`Tối`) và xuất thẳng thành các CapCut Desktop draft stringout có thanh text phân đoạn theo màu.
3. **`building-wedding-multicam`** — Tự động đồng bộ nhiều góc máy + mic rời (lễ cưới, phát biểu) bằng âm thanh và dựng thành CapCut multicam draft dạng xếp lớp (`stacked`) để chỉnh lại 10–20% cuối cực nhanh.
4. **`building-wedding-doc-edits`** — Ghép toàn bộ ngày cưới theo trình tự thời gian vào 1 CapCut Doc Edit draft, tự cắt First Dance 2 góc theo nhịp nhạc và chừa sẵn track nhạc.

---

## Yêu cầu trên máy

- **Antigravity**
- **Python 3.9+**
- **CapCut Desktop**
- **FFmpeg** (có `ffprobe` và filter `vidstabdetect`, ví dụ trên macOS: `brew install ffmpeg`)
- *(Tùy chọn cho multicam lễ cưới / phát biểu)* **`whisper-cpp`** (`brew install whisper-cpp`) và model `ggml-small.bin` (tiếng Việt + Anh) hoặc `ggml-tiny.en.bin` (tiếng Anh) tại `~/.cache/whisper/`

---

## Cài đặt

### macOS / Linux
```bash
mkdir -p ~/.gemini/config/plugins
git clone https://github.com/nguyenquanghuy1791-design/wedding-edit-plugin.git ~/.gemini/config/plugins/wedding-edit
```

### Windows (PowerShell)
```powershell
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.gemini\config\plugins" | Out-Null
git clone https://github.com/nguyenquanghuy1791-design/wedding-edit-plugin.git "$env:USERPROFILE\.gemini\config\plugins\wedding-edit"
```

Sau khi clone xong, Antigravity sẽ tự nhận plugin `wedding-edit` ngay ở lượt chat tiếp theo (nếu mở trang **Customizations / Plugins** chưa thấy ngay, chỉ cần mở lại app).

### Cập nhật lên bản mới
```bash
git -C ~/.gemini/config/plugins/wedding-edit pull
```
*(File phong cách dựng cá nhân `~/.gemini/config/wedding-edit-style.md` nằm ngoài thư mục plugin nên sẽ không bao giờ bị ghi đè khi cập nhật.)*

---

## Bắt đầu sử dụng

Mở Antigravity và thử các câu lệnh sau:
- **Kiểm tra máy & học gu dựng:** `"Check my CapCut wedding edit setup and learn my editing style from a past wedding"`
- **Chọn lọc footage (Cull):** `"Cull raw wedding footage into Morning, Reception, and Evening CapCut stringout drafts"`
- **Dựng Multicam lễ cưới / phát biểu:** `"Sync multi-camera ceremony or speeches footage and build a CapCut multicam draft"`
- **Dựng Doc Edit cả ngày:** `"Assemble a full-day CapCut wedding doc edit from my culled stringouts"`
