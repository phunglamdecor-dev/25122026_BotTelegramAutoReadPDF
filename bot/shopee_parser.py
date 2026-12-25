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
         "T ổ ng" -> "Tong"). KHONG xoa neu trai la chu hoa gom nhieu ky tu
         (vi du: "SL", "VND") de kho bi loi "SL san pham" -> "SLsản phẩm".
         Giu nguyen khoang trang xung quanh chu so, dau dau cau va cac tu
         binh thuong.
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
            #   - trai KHONG la toan chu hoa (de bao loi "SL", "VND", ...)
            #   - (trai la 1 ky tu) HOAC (trai 2-4 ky tu VA phai 1-2 ky tu)
            is_all_upper = prev_word_alpha.isupper() and len(prev_word_alpha) >= 2
            if (
                prev_word_alpha
                and not is_all_upper
                and prev_word_alpha[-1].isalpha()
                and nxt.isalpha()
                and nxt.islower()
                and (
                    len(prev_word_alpha) == 1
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


def extract_products_from_section(content_section: str) -> list[dict]:
    """Trich xuat danh sach san pham tu khoang noi dung hang.

    Mau: "1. ... ||3 Dây Kim Tuyến 2m, SL: 2"
    Tra ve list dict: {"index": "1", "loai_hang": "3 Dây Kim Tuyến 2m", "so_luong": "2"}
    """
    products: list[dict] = []

    # Pattern 1: "<chi so>. <noi dung>" - tach boi "<chi so tiep theo>." hoac cuoi chuoi
    product_split_pattern = re.compile(
        r"(\d+)\.\s+(.+?)(?=\s+\d+\.\s+|$)",
        flags=re.DOTALL,
    )

    matches = list(product_split_pattern.finditer(content_section))
    if not matches:
        # Pattern 2 fallback: tim "<chi so>." bat ky o dau, lay den ket thuc hoac "<chi so>." tiep theo
        product_split_pattern = re.compile(
            r"(\d+)\.\s+([^\d]*(?:\d[^\d]*)*)",
        )
        matches = list(product_split_pattern.finditer(content_section))

    for m in matches:
        index = m.group(1)
        rest = m.group(2).strip()
        if not rest:
            continue

        loai_hang = ""
        so_luong = ""

        if "||" in rest:
            # Lay phan sau "||"
            pipe_parts = rest.split("||", 1)
            after_pipe = pipe_parts[1].strip()
            # Loai bo ", SL: <so>" hoac " SL: <so>" o cuoi
            sl_match = re.search(
                r",?\s*SL\s*:\s*(\d+)\s*$", after_pipe, flags=re.IGNORECASE
            )
            if sl_match:
                so_luong = sl_match.group(1)
                loai_hang = after_pipe[: sl_match.start()].strip()
            else:
                loai_hang = after_pipe
            # Bo dau phay o cuoi neu co
            loai_hang = loai_hang.rstrip(",").strip()
        else:
            # Fallback: lay ten truoc "SL:"
            sl_match = re.search(
                r",?\s*\bSL\s*:\s*(\d+)\s*$", rest, flags=re.IGNORECASE
            )
            if sl_match:
                so_luong = sl_match.group(1)
                loai_hang = rest[: sl_match.start()].strip()
                loai_hang = loai_hang.rstrip(",").strip()
            else:
                loai_hang = rest
                loai_hang = loai_hang.rstrip(",").strip()

        products.append(
            {"index": index, "loai_hang": loai_hang, "so_luong": so_luong}
        )

    return products


def extract_noi_dung_hang(text: str) -> dict | None:
    """Trich xuat khung 'Noi dung hang' tu text PDF phieu gui hang (Shopee/SPX).

    Luong xu ly:
      1. Chuan hoa text (normalize_pdf_text).
      2. Tim vi tri bat dau tu chuoi "Noi dung hang" (khong dau, khong phan biet hoa thuong).
      3. Tim vi tri ket thuc tai cac mốc dung.
      4. Lay doan giua bat dau va ket thuc.
      5. Trich xuat cac san pham theo mau "<chi so>. ... ||<loai hang>, SL: <so luong>"
      6. Tra ve dict {"header":..., "products":[...]} hoac None neu khong tim thay
         HOAC neu products rỗng (de bot fallback ve luong tom tat cu).

    Tra ve dict neu tim thay co san pham, nguoc lai tra ve None.
    """
    if not text:
        return None

    # Chuan hoa truoc khi parse
    norm_text = normalize_pdf_text(text)
    if not norm_text:
        return None

    # Chuan hoa de debug
    logger.debug("SHOPEE_PARSER_NORMALIZED: %s", norm_text[:500])

    # Tim vi tri bat dau "Noi dung hang" (khong dau, cho phep khoang trang giua cac ky tu)
    start_marker_norm = _strip_diacritics("Noi dung hang").lower()
    text_norm_for_search = _strip_diacritics(norm_text.lower())
    start_pos = _flexible_find(text_norm_for_search, start_marker_norm)
    if start_pos == -1:
        logger.debug("SHOPEE_PARSER: khong tim thay 'Noi dung hang'")
        return None

    # Lay doan van bat dau tu vi tri bat dau (dung norm_text goc de giu chu in hoa/hop le)
    section = norm_text[start_pos:]

    # Tim vi tri ket thuc tai cac moc dung (so sanh sau khi normalize, cho phep khoang trang)
    end_pos = len(section)
    section_norm = _strip_diacritics(section.lower())
    for marker in END_MARKERS_NORMALIZED:
        marker_norm = _strip_diacritics(marker.lower())
        pos = _flexible_find(section_norm, marker_norm)
        if pos != -1 and pos < end_pos:
            end_pos = pos

    # Cat doan noi dung hang
    content_section = section[:end_pos].strip()
    if not content_section:
        logger.debug("SHOPEE_PARSER: content_section rong")
        return None

    logger.debug("SHOPEE_PARSER_CONTENT_SECTION: %s", content_section[:500])

    # Trich xuat san pham
    products = extract_products_from_section(content_section)
    logger.debug("SHOPEE_PARSER_PRODUCTS: %s", products)

    # Lay header (phan truoc san pham dau tien, chua "Tong SL")
    header = ""
    if products:
        first_idx = products[0]["index"]
        # Tim vi tri san pham dau tien (bat ky o dau trong chuoi, khong chi o dau dong)
        first_pattern = re.compile(
            rf"\b{re.escape(first_idx)}\.\s+", flags=re.IGNORECASE
        )
        m = first_pattern.search(content_section)
        if m and m.start() > 0:
            header = content_section[: m.start()].strip()
            # Chi giu phan chua "Tong SL" neu co
            if "tong sl" not in _strip_diacritics(header.lower()):
                header = ""
    else:
        # Khong co san pham khop mau -> tra ve None de bot fallback ve tom tat cu
        logger.debug("SHOPEE_PARSER: khong co san pham khop mau, tra ve None")
        return None

    if not products and not header:
        return None

    return {"header": header, "products": products}


def format_noi_dung_hang_message(file_name: str, data: dict) -> str:
    """Dinh dang tin nhan tra ve Telegram: ten file + danh sach rut gon.

    Format:
      📄 Tóm tắt tệp: <b><ten_file></b>
      1,
      loại hàng : <loai hang>
      Số Lượng : <so luong>
    """
    safe_name = html.escape(file_name or "file PDF")
    products = data.get("products", [])
    header = data.get("header", "")

    lines: list[str] = []
    lines.append(f"📄 Tóm tắt tệp: <b>{safe_name}</b>")
    if header:
        safe_header = html.escape(header)
        lines.append(safe_header)
    for p in products:
        idx = p.get("index", "")
        loai = p.get("loai_hang", "")
        so_luong = p.get("so_luong", "")
        lines.append(f"{idx},")
        if loai:
            safe_loai = html.escape(loai)
            lines.append(f"loại hàng : {safe_loai}")
        if so_luong:
            lines.append(f"Số Lượng : {so_luong}")

    return "\n".join(lines)


def extract_content_blocks(text: str) -> dict[str, dict | None]:
    """Trich xuat cac khoang thong tin co thong dung tu phieu gui hang.

    Tra ve dict voi cac khoa:
      - 'noi_dung_hang': dict ket qua extract_noi_dung_hang hoac None
    """
    result: dict[str, dict | None] = {
        "noi_dung_hang": None,
    }

    noi_dung = extract_noi_dung_hang(text)
    if noi_dung:
        result["noi_dung_hang"] = noi_dung

    return result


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
