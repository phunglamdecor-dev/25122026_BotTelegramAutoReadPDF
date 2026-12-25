# Telegram Bot Tóm Tắt PDF (24/7)

Bot chạy 24/7, lắng nghe file PDF được gửi vào nhóm/supergroup, trích xuất văn bản, tóm tắt ngắn gọn bằng tiếng Việt và trả lời ngay trong nhóm đó.

## Cấu trúc thư mục

```
telegram_pdf_bot/
├── config.example.json     # Mẫu cấu hình (sao chép thành config.json và điền giá trị thực)
├── config.json             # File cấu hình chính (chứa token thật - KHÔNG commit)
├── .gitignore
├── main.py                 # Điểm khởi chạy (chế độ polling)
├── requirements.txt        # Thư viện Python cần thiết
├── README.md               # Tài liệu này
├── run.bat                 # Script khởi động trên Windows
├── bot/
│   ├── __init__.py
│   ├── config.py           # Đọc cấu hình từ config.json
│   ├── logger.py           # Ghi log ra console + file logs/bot.log
│   ├── pdf_utils.py        # Tải PDF, trích xuất text, chunk, dọn file tạm
│   ├── summarizer.py       # Tóm tắt (LLM hoặc fallback nội giản)
│   └── handlers.py         # Xử lý tin nhắn, chống trùng, giới hạn kích thước
├── temp/                   # Thư mục lưu file PDF tạm (xóa tự động sau khi xử lý)
└── logs/                   # Thư mục lưu file log (tự động tạo)
```

## Cài đặt nhanh

1. Tạo và kích hoạt môi trường ảo (khuyên dùng):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

2. Cài đặt thư viện:

```powershell
pip install -r requirements.txt
```

3. Sao chép mẫu cấu hình và điền thông tin:

```powershell
copy config.example.json config.json
# Mở config.json và điền telegram_bot_token (bắt buộc)
# summary_llm_api_key để trống để dùng chế độ trích xuất (không cần LLM)
```

## Cấu hình (`config.json`)

| Khóa | Bắt buộc | Mô tả |
|------|----------|-------|
| `telegram_bot_token` | Có | Token bot từ @BotFather |
| `summary_llm_api_key` | Không | API key cho dịch vụ tóm tắt (OpenAI hoặc tương thích) |
| `summary_llm_base_url` | Không | URL cơ sở API (mặc định `https://api.openai.com/v1`) |
| `summary_llm_model` | Không | Mô hình LLM (mặc định `gpt-4o-mini`) |
| `max_file_size_mb` | Không | Giới hạn dung lượng PDF (mặc định `20`) |
| `max_chunk_chars` | Không | Kích thước mỗi đoạn văn bản trước khi tóm tắt (mặc định `4000`) |
| `temp_dir` | Không | Thư mục lưu file tạm (mặc định `./temp`) |
| `poll_interval` | Không | Khoảng cách polling (giây, mặc định `1.0`) |
| `request_timeout` | Không | Timeout gọi Telegram API (giây, mặc định `30`) |
| `log_level` | Không | Mức độ log: DEBUG, INFO, WARNING, ERROR (mặc định `INFO`) |

Biến môi trường chỉ dùng để ghi đè tùy chọn (ví dụ `TELEGRAM_BOT_TOKEN`), nguồn chính là `config.json`.

Nếu để trống `summary_llm_api_key`, bot sẽ dùng tóm tắt trích xuất nội giản (không cần LLM).

## Chạy bot

```powershell
.\run.bat
```

`run.bat` sẽ hỏi chọn chế độ:
- `1)` Chỉ chạy bot (polling)
- `2)` Chỉ chạy giao diện giám sát web (dashboard)
- `3)` Chạy cả hai (bot + dashboard)

Bot sẽ chạy liên tục ở chế độ polling (long polling), phù hợp chạy 24/7 trên VPS/server.

### Chuyển sang webhook (nếu cần)

Thay `application.run_polling(...)` ở cuối `main.py` bằng:

```python
application.run_webhook(
    listen="0.0.0.0",
    port=8443,
    url_path=config.TELEGRAM_BOT_TOKEN,
    webhook_url="https://<domain-cua-ban>/" + config.TELEGRAM_BOT_TOKEN,
)
```

Lưu ý: webhook yêu cầu máy chủ có HTTPS công khai. Đăng ký webhook qua @BotFather hoặc gọi API `setWebhook`.

## Giao diện giám sát (dashboard)

Khi chọn chế độ 2 hoặc 3, truy cập `http://127.0.0.1:5000` để xem:
- Thống kê hoạt động (tổng PDF, thành công, lỗi, PDF scan)
- Lịch sử log hoạt động (tự động làm mới mỗi 5 giây)
- Lọc theo mức độ log (INFO, WARNING, ERROR, DEBUG)

## Quyền bot trong nhóm

1. Thêm bot vào nhóm/supergroup.
2. Nhấn vào tên nhóm → **Thành viên** → chọn bot → cho quyền:
   - **Đọc tin nhắn** (Read messages): bot cần xem tin nhắn chứa file.
   - **Gửi tin nhắn** (Send messages): để trả lời tóm tắt.
   - (Tùy chọn) **Xóa tin nhắn** nếu bạn muốn bot dọn tin nhắn thông báo trung gian.
3. **Privacy Mode** (@BotFather → `/setprivacy`):
   - Nếu bật Privacy Mode, bot chỉ nhận tin nhắn khi được g `/botname` hoặc reply bot.
   - Để bot tự động đọc file PDF mà không cần mention, hãy **tắt Privacy Mode** (`/setprivacy` → Disable).
   - Lưu ý: với Privacy Mode tắt, bot có thể đọc tất cả tin nhắn trong nhóm (chỉ trong nhóm, không ảnh hưởng chat riêng).

## Xử lý đặc biệt

- **PDF scan / không có text layer**: Nếu trích xuất trả về chuỗi rỗng, bot sẽ thông báo rõ ràng trong nhóm thay vì crash.
- **Giới hạn dung lượng**: File vượt quá `max_file_size_mb` sẽ bị từ chối với thông báo.
- **File tạm**: Tất cả file PDF tải về được xóa ngay sau khi xử lý xong (không thành công hay thành công).
- **PDF dài**: Nội dung được chia đoạn (`chunk`) trước khi tóm tắt để không vượt quá giới hạn context/token.
- **Chống trùng/spam**: Bot bỏ qua tin nhắn của chính nó và theo dõi `message_id` đã xử lý trong phiên chạy.
- **Rate limit / timeout**: `python-telegram-bot` tự xử lý retry khi Telegram trả về `429 Too Many Requests`; timeout gọi API được cấu hình qua `request_timeout`.

## Xây dựng chạy làm dịch vụ Windows (tùy chọn)

Nếu muốn chạy như dịch vụ Windows 24/7, có thể dùng `nssm` hoặc tạo task lên lịch chạy `python main.py` khi khởi động.
