import logging
import re
import html
import unicodedata

logger = logging.getLogger(__name__)

# Marker ket thuc khung "Noi dung hang" (khong dau, de so sanh)
END_MARKERS_NORMALIZED = [
    "nguoi gui phai cam ket",
    "tien thu nguoi nhan",
    "chi dan giao hang",
    "chu ky nguoi nhan",
    "chuyen hoan sau",
    "giao hang toan quoc",
    "tuyen nv giao hang",
    "theo dieu kien dieu khoan",
    "ngay dat hang",
    "ma van don",
    "ma don hang",
    "khoi luong toi da",
]


def _strip_diacritics(text: str) -> str:
    """Loai dau tieng Viet de so sanh khong phan biet dau."""
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def normalize_pdf_text(text: str) -> str:
    """Chuan hoa text tu pypdf truoc khi parse.

    Buoc xu ly:
      1. Gom tat ca khoang trang/xuong dong thanh mot khoang trang don.
      2. Xoa khoang trang giua cac ky tu tieng Viet bi tach chi khi
         trai la doan ngan (1-2 ky tu) va phai bat dau bang chu cai thuong
         (vi du: "P hamDecor" -> "PhamDecor", "D ây" -> "Dây",
         "T ổ ng" -> "Tong"). Giu nguyen khoang trang xung quanh chu so,
         dau dau cau va cac tu binh thuong ("Nội dung", "sản phẩm").
      3. Gom nhieu khoang trang lien lap lai thanh mot.
    """
    if not text:
        return ""

    # 1. Gom tat khoang trang trang (bao gom \n, \t, \r) thanh mot khoang trang don
    text = re.sub(r"\s+", " ", text)

    # 2. Xoa khoang trang giua hai doan ngan neu trai la 1-2 ky tu chu cai
    #    (hoac trai 3-4 ky tu va phai la 1-2 ky tu) va phai bat dau bang chu cai thuong
    #    (gom tu bi b'e dong / tach dau tieng Viet)
    result: list[str] = []
    current_word: list[str] = []  # cac ky tu cua tu hien dang xay dung
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == " ":
            nxt = text[i + 1] if i + 1 < n else ""
            # Dem so ky tu chu cai o cuoi current_word (bo qua dau ngoai)
            alpha_len = 0
            for ch in reversed(current_word):
                if ch.isalpha():
                    alpha_len += 1
                else:
                    break
            prev_word_alpha = "".join(current_word[-alpha_len:]) if alpha_len else ""
            # Dem do dai cua doan phai (kep tiep)
            right_len = 0
            j = i + 1
            while j < n and text[j].isalpha():
                right_len += 1
                j += 1
            # Chi xoa khoang trang neu:
            #   - hai ben deu la chu cai
            #   - doan phai bat dau bang chu cai thuong
            #   - (trai 1-2 ky tu) HOAC (trai 3-4 ky tu va phai 1-2 ky tu)
            if (
                prev_word_alpha
                and prev_word_alpha[-1].isalpha()
                and nxt.isalpha()
                and nxt.islower()
                and (
                    (1 <= len(prev_word_alpha) <= 2)
                    or (1 <= len(prev_word_alpha) <= 4 and 1 <= right_len <= 2)
                )
            ):
                # Gom vao tu hien tai, bo khoang trang
                i += 1
                continue
            # Ket thuc tu hien tai, them khoang trang
            if current_word:
                result.append("".join(current_word))
                current_word = []
            result.append(" ")
        else:
            current_word.append(c)
        i += 1

    # Them cuoi cung
    if current_word:
        result.append("".join(current_word))

    text = "".join(result)

    # 3. Gom nhieu khoang trang lien lap
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def _contains_marker(line: str, marker: str) -> bool:
    """Kiem tra line chua marker (khong phan biet hoa thuong va dau tieng Viet)."""
    line_norm = _strip_diacritics(line.lower())
    marker_norm = _strip_diacritics(marker.lower())
    return marker_norm in line_norm


def _flexible_find(text_norm: str, marker_norm: str) -> int:
    """Tim vi tri marker trong text, cho phep khoang trang trang giua cac ky tu.

    Dung de tim "Noi dung hang" ngay ca khi pypdf da tach dau tieng Viet
    va gom nhung tu (vi du: "N o i d u n g h a n g" van khop voi "Noi dung hang").
    """
    if not marker_norm:
        return -1
    # Bo khoang trang trong marker, chen \s* giua moi ky tu de cho phep
    # tim kiem linh hoat (tu bi gom nhung hoac tach khoang trang).
    marker_chars = [c for c in marker_norm if c != ' ']
    if not marker_chars:
        return -1
    pattern = r"\s*".join(re.escape(c) for c in marker_chars)
    match = re.search(pattern, text_norm, flags=re.IGNORECASE)
    return match.start() if match else -1


def extract_noi_dung_hang(text: str) -> str | None:
    """Trich xuat khung 'Noi dung hang' tu text PDF phieu gui hang (Shopee/SPX).

    Luong xu ly:
      1. Chuan hoa text (normalize_pdf_text).
      2. Tim vi tri bat dau tu chuoi "Noi dung hang" (khong dau, khong phan biet hoa thuong).
      3. Tim vi tri ket thuc tai cac mốc dung (nguoi gui phai cam ket, tien thu nguoi nhan, ...).
      4. Lay doan giua bat dau va ket thuc.
      5. Trich xuat tieu header (co "Tong SL") va cac dong san pham khop mau:
         "<chi so>. <ten ...> ... SL: <so luong>"
      6. Tra ve chuoi da chuan hoa hoac None neu khong tim thay.

    Tra ve chuoi da chuan hoa neu tim thay, nguoc lai tra ve None.
    """
    if not text:
        return None

    # Chuẩn hóa trước khi parse
    norm_text = normalize_pdf_text(text)
    if not norm_text:
        return None

    # Tìm vị trí bắt đầu "Noi dung hang" (không dấu, cho phép khoảng trắng giữa các ký tự)
    start_marker_norm = _strip_diacritics("Noi dung hang").lower()
    text_norm_for_search = _strip_diacritics(norm_text.lower())
    start_pos = _flexible_find(text_norm_for_search, start_marker_norm)
    if start_pos == -1:
        return None

    # Lấy đoạn văn bản từ vị trí bắt đầu (dùng norm_text gốc để giữ chữ in hoa/hợp lệ)
    section = norm_text[start_pos:]

    # Tìm vị trí kết thúc tại các mốc dừng (so sánh sau khi normalize, cho phép khoảng trắng)
    end_pos = len(section)
    section_norm = _strip_diacritics(section.lower())
    for marker in END_MARKERS_NORMALIZED:
        marker_norm = _strip_diacritics(marker.lower())
        pos = _flexible_find(section_norm, marker_norm)
        if pos != -1 and pos < end_pos:
            end_pos = pos

    # Cắt đoạn nội dung hàng
    content_section = section[:end_pos].strip()
    if not content_section:
        return None

    # Trích xuất các dòng sản phẩm khớp mẫu: "<chi so>. <ten ...> ... SL: <so luong>"
    product_pattern = re.compile(
        r"(\d+)\.\s+(.+?)\s+SL\s*:\s*(\d+)",
        flags=re.IGNORECASE,
    )

    products: list[str] = []
    first_product_pos = -1
    for m in product_pattern.finditer(content_section):
        idx = m.group(1)
        name = m.group(2).strip()
        qty = m.group(3)
        products.append(f"{idx}. {name} ... SL: {qty}")
        if first_product_pos == -1:
            first_product_pos = m.start()

    # Trích xuất header (phần trước sản phẩm đầu tiên, chứa "Tong SL")
    header = ""
    if products:
        if first_product_pos > 0:
            header = content_section[:first_product_pos].strip()
            # Chỉ giữ phần chứa "Tong SL" nếu có
            if "tong sl" not in _strip_diacritics(header.lower()):
                header = ""
    else:
        # Không có sản phẩm khớp mẫu, giữ toàn bộ section làm header nếu có "Tong SL"
        if "tong sl" in _strip_diacritics(content_section.lower()):
            header = content_section

    # Xây dựng kết quả
    result_parts: list[str] = []
    if header:
        result_parts.append(header)
    for p in products:
        result_parts.append(p)

    if not result_parts:
        return None

    return "\n".join(result_parts)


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
    """Loc bo quang bao/footer cuoi cung truoc khi HTML-escape va gui Telegram."""
    if not text:
        return text

    # Loai cac dong chua quang bao/footer
    lines = text.split("\n")
    kept: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        line_norm = _strip_diacritics(stripped.lower())
        is_ad = False
        for marker in END_MARKERS_NORMALIZED:
            if marker in line_norm:
                is_ad = True
                break
        if not is_ad:
            kept.append(stripped)

    return "\n".join(kept).strip()
