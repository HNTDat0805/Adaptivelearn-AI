## Tóm tắt thay đổi
<!-- Mô tả ngắn gọn mục đích, nguyên nhân và phạm vi thay đổi -->

- **Phase liên quan (01–12)**: `Phase XX`
- **Phạm vi**: `Backend` / `Frontend` / `Database` / `CI/CD` / `Docs`

## Danh sách kiểm tra Engineering Governance

### Chất lượng mã nguồn & Kiểm thử
- [ ] Backend đạt chuẩn: `uv lock --check`, `uv run ruff format --check .`, `uv run ruff check .`, `uv run mypy backend/app`, `uv run pytest -v`
- [ ] Frontend đạt chuẩn: `biome check ./`, `tsc -p tsconfig.build.json --noEmit`, `playwright --project=unit`, `playwright --project=chromium-mocked`, `vite build`
- [ ] Nếu thay đổi schema DB: đã tạo migration mới (không sửa migration đã commit) và kiểm chứng `alembic upgrade head` + `downgrade -1` + `upgrade head`

### Bảo mật, Phân quyền & Phạm vi AI
- [ ] Không hardcode secret, mật khẩu, cổng hoặc URL môi trường; không commit `.env`
- [ ] Bảo toàn đúng 3 vai trò tách biệt (`STUDENT`, `TEACHER`, `ADMIN`) và kiểm tra phòng chống IDOR
- [ ] Bảo toàn nguyên tắc **AI Attention Monitoring Only** (`Tín hiệu quan sát ≠ Kết luận gian lận`, không khôi phục Adaptive Learning)

### Tài liệu
- [ ] Đã cập nhật [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) và tài liệu liên quan nếu hành vi/kiến trúc thay đổi

