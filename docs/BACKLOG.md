# Backlog

- [ ] CI: workflow chạy `uv run pytest -q` và `uv run ruff check .` cho mỗi PR (Buổi 4: PR mồi #16 cho thấy
      repo chưa có CI; lỗi che key chỉ bị bắt khi chạy test tay).
- [ ] Spec 001c: timeout / mức thinking / streaming. Số liệu 02/12: 3.6-flash 20–60s+, read 60s cắt ~1/3 lần chạy.
- [ ] Xác nhận định dạng 429 thật (retryDelay / Retry-After): lần sau gặp 429, lưu body + header.
- [ ] Cân nhắc ghim GitHub Actions theo commit SHA thay vì @v1 (supply chain).