import logging
import re
import html
import unicodedata

logger = logging.getLogger(__name__)

# Marker bat dau khung "Nội dung hàng"
START_MARKER = "Nội dung hàng"

# Marker ket thuc khung (dung luon khi gap)
END_MARKERS = [
    "Người gửi phải cam kết",
    "Tiền thu Người nhận",
    "Chỉ dẫn giao hàng",
    "Chữ ký người nhận",
    "Chuyển hoàn sau",
    "Giao hàng toàn quốc",
    "Tuyển NV Giao hàng",
    "Theo điều kiện điều khoản",
]


def _strip_diacritics(text: str) -> str:
    """Loại dấu tiếng Việt để so sánh không phân biệt dấu."""
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _contains_marker(line: str, marker: str) -> bool:
    """Kiểm tra line chứa marker (không phân biệt hoa thường và dấu tiếng Việt)."""
    line_norm = _strip_diacritics(line.lower())
    marker_norm = _strip_diacritics(marker.lower())
    return marker_norm in line_norm


def _is_end_marker(line: str) -> bool:
    """Kiểm tra một dòng có phải dấu hiệu kết thúc khung 'Nội dung hàng' không."""
    for marker in END_MARKERS:
        if _contains_marker(line, marker):
            return True
    return False


# Cac tu/from quang bao/footer can loc bo neu fallback ve luong trich xuat chung
FOOTER_AD_PATTERNS = [
    r"Giao hàng toàn quốc",
    r"Tuyển NV Giao hàng",
    r"Theo điều kiện điều khoản",
    r"0\s*₫|0\s*VNĐ|0\s*VND",
    r"Mã vận đơn",
    r"Người gửi:",
    r"Người nhận:",
    r"Điện thoại:",
    r"Địa chỉ:",
]


def _normalize_broken_words(text: str) -> str:
    """Chuẩn hóa khoảng trắng và ngắt dòng bị tách chữ.

    Ví dụ:
      - "đi ề u" -> "điều" (khong lam duoc toan bo, chi xoa khoang trang thua)
      - "P\nhamDecor" -> "PhamDecor"
      - "abc xyz" -> "abc xyz"
    """
    lines = text.split("\n")
    result_lines: list[str] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        result_lines.append(line)

    # Noi cac dong bi b'e tu (khong co so thu tu dau dong, khong co dau cau cuoi dong truoc)
    merged: list[str] = []
    for line in result_lines:
        if merged and not re.match(r"^\d+[\.\)]", line) and not re.search(r"[.!?…]$", merged[-1]):
            prev = merged.pop()
            # Neu prev la doan ngan (1-2 ky tu) -> gop khong khoang trang (vi du "P" + "hamDecor" -> "PhamDecor")
            if len(prev.strip()) <= 2:
                merged.append(f"{prev}{line}")
            else:
                merged.append(f"{prev} {line}")
        else:
            merged.append(line)

    text = "\n".join(merged)

    # Xoa khoang trang thua giua cac tu
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def extract_noi_dung_hang(text: str) -> str | None:
    """Trich xuat khung 'Noi dung hang' tu text PDF phieu gui hang.

    Tra ve chuoi da chuan hoa neu tim thay, nguoc lai tra ve None.
    """
    if not text:
        return None

    lines = text.split("\n")
    start_idx: int | None = None

    # Tim dong bat dau chua "Noi dung hang" (khong phan biet dau)
    for i, line in enumerate(lines):
        if _contains_marker(line, START_MARKER):
            start_idx = i
            break

    if start_idx is None:
        return None

    # Thu nhat dong bat dau va cac dong lien ke cho den khi gap end marker
    collected: list[str] = []
    for j in range(start_idx, len(lines)):
        line = lines[j].strip()
        if not line:
            continue
        if _is_end_marker(line):
            break
        collected.append(line)

    if not collected:
        return None

    # Chuan hoa
    raw = "\n".join(collected)
    normalized = _normalize_broken_words(raw)

    return normalized


def extract_content_blocks(text: str) -> dict[str, str | None]:
    """Trich xuat cac khoang thong tin co thong dung tu phieu gui hang.

    Tra ve dict voi cac khoa:
      - 'noi_dung_hang': noi dung khoang 'Noi dung hang' hoac None
    """
    result: dict[str, str | None] = {
        "noi_dung_hang": None,
    }

    noi_dung = extract_noi_dung_hang(text)
    if noi_dung:
        result["noi_dung_hang"] = noi_dung

    return result


def format_noi_dung_hang_message(file_name: str, noi_dung: str) -> str:
    """Dinh dang tin nhan tra ve Telegram: ten file + phan 'Noi dung hang'."""
    safe_name = html.escape(file_name or "file PDF")
    safe_content = html.escape(noi_dung or "")
    return f"📄 <b>{safe_name}</b>\n\n📦 <b>Noi dung hang:</b>\n{safe_content}"


def filter_footer_ads(text: str) -> str:
    """Loc bo cac dong quang bao/footer pho bien neu fallback ve luong trich xuat chung."""
    if not text:
        return text

    lines = text.split("\n")
    kept: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            kept.append("")
            continue
        is_ad = False
        line_norm = _strip_diacritics(stripped.lower())
        for pat in FOOTER_AD_PATTERNS:
            pat_norm = _strip_diacritics(pat.lower())
            if re.search(pat_norm, line_norm, flags=re.IGNORECASE):
                is_ad = True
                break
        if not is_ad:
            kept.append(stripped)

    return "\n".join(kept).strip()
