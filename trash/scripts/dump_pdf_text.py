"""Script debug tam: in raw_text pdfplumber (layout=False hoan toan va layout=True),
danh sach chua "ngay"/"dat"/"2026" kèm toa do (x0, top), va log trung gian
(label/phan loai, order_date, items) truoc formatter cua luong Shopee/SPX.

KHONG sua logic boc tach bang, ROI, da trang hay format tin nhan Telegram chinh.
"""

import codecs
import os
import sys

import pdfplumber

# Dieu chinh stdout/stderr ra UTF-8 de in duoc ky tieng Viet (tranh loi cp1252
# tren cong co PowerShell/Windows).
sys.stdout = codecs.getwriter("utf-8")(sys.stdout.buffer, errors="replace")
sys.stderr = codecs.getwriter("utf-8")(sys.stderr.buffer, errors="replace")

# Dua vao bot de su dung chung ham phat hien (chi doc, khong sua logic chinh).
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.table_detector import (  # noqa: E402
    detect_product_table,
    parse_shopee_products,
    detect_shopee_spx_block,
)
from bot.shopee_parser import (  # noqa: E402
    extract_shopee_order_date,
)

KEYS = ("ngay", "dat", "2026")


def dump_page(page, page_idx: int) -> None:
    """In raw_text va words lien quan cua 1 trang."""
    print("=" * 70)
    print(f"TRANG {page_idx} (size={page.width} x {page.height})")
    print("=" * 70)

    # 1. raw_text layout=False (xoa khoang trang, doc thanh 1 chuoi)
    text_flat = page.extract_text(layout=False) or ""
    print("\n--- raw_text layout=False (repr) ---")
    print(repr(text_flat))

    # 2. raw_text layout=True (giu nguyen cuo dong, doc thanh 1 chuoi)
    text_layout = page.extract_text(layout=True) or ""
    print("\n--- raw_text layout=True (repr) ---")
    print(repr(text_layout))

    # 3. Words chua "ngay"/"dat"/"2026" kèm toa do (x0, top)
    print("\n--- Words chua 'ngay'/'dat'/'2026' (x0, top, text) ---")
    words = page.extract_words(keep_blank_chars=False, use_text_flow=False) or []
    found = False
    for w in words:
        t = (w.get("text") or "").lower()
        if any(k in t for k in KEYS):
            found = True
            print(
                f"  x0={w['x0']:.1f} top={w['top']:.1f} "
                f"x1={w['x1']:.1f} bottom={w['bottom']:.1f} text={w['text']!r}"
            )
    if not found:
        print("  (khong co tu nao chua 'ngay'/'dat'/'2026')")


def log_intermediate(pdf_path: str, page_idx: int) -> None:
    """Log thong tin trung gian (label/phan loai, order_date, items)
    truoc formatter cua luong Shopee/SPX (chi doc, khong sua logic chinh)."""
    print("\n" + "=" * 70)
    print(f"LOG TRUNG GIAN TRANG {page_idx} (truoc formatter Shopee/SPX)")
    print("=" * 70)

    # Phat hien nguon don (TikTok Shop / Shopee-SPX / unknown)
    detection = detect_product_table(pdf_path, page_idx=page_idx)
    source = getattr(detection, "source", "unknown")
    print(f"\n[Phan loai] source={source!r} page={getattr(detection, 'page', page_idx)}")

    # Lay toan bo text cua trang de bo tach Shopee
    text = ""
    try:
        with pdfplumber.open(pdf_path) as pdf2:
            page_text = pdf2.pages[page_idx].extract_text(layout=False) or ""
            text = page_text
    except Exception as exc:
        print(f"[LOI] Khong the doc text trang {page_idx}: {exc}")
        text = ""

    # Trich xuat ngay dat hang strict (truoc formatter)
    order_date = extract_shopee_order_date(text)
    print(f"[Order date] order_date={order_date!r}")

    # Bo tach san pham Shopee (truoc formatter)
    parsed = parse_shopee_products(text)
    products = parsed.get("products", [])
    print(f"[Items] so luong san pham={len(products)}")
    for i, p in enumerate(products, start=1):
        print(
            f"  [{i}] ten_san_pham={p.get('ten_san_pham', '')!r} "
            f"so_luong={p.get('so_luong', '')!r}"
        )

    # Log them tu detect_shopee_spx_block (raw_line, _order_date)
    spx = detect_shopee_spx_block(text, page_idx=page_idx)
    if spx is not None:
        print(
            f"[SPX block] source={spx.source!r} rows={len(spx.rows)} "
            f"_order_date={getattr(spx, '_order_date', None)!r}"
        )
        for i, row in enumerate(spx.rows, start=1):
            print(
                f"  row[{i}] ten_san_pham={row.get('ten_san_pham', '')!r} "
                f"so_luong={row.get('so_luong', '')!r} "
                f"raw_line={row.get('raw_line', '')!r}"
            )
    else:
        print("[SPX block] khong phat hien khoi 'Noi dung hang'")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Su dung: python scripts/dump_pdf_text.py <duong_dan_pdf> [trang]")
        print("  <duong_dan_pdf>: duong dan den tap tin PDF")
        print("  [trang]: chi so trang can dump (mac dinh 0)")
        return 1

    pdf_path = argv[1]
    page_idx = int(argv[2]) if len(argv) > 2 else 0

    if not os.path.exists(pdf_path):
        print(f"[LOI] Khong tim thay tap tin: {pdf_path}")
        return 1

    try:
        with pdfplumber.open(pdf_path) as pdf:
            total = len(pdf.pages)
            if page_idx < 0 or page_idx >= total:
                print(
                    f"[LOI] Chi so trang {page_idx} khong hop le (co {total} trang)."
                )
                return 1
            page = pdf.pages[page_idx]
            dump_page(page, page_idx)
    except Exception as exc:
        print(f"[LOI] Khong the mo PDF '{pdf_path}': {exc}")
        return 1

    log_intermediate(pdf_path, page_idx)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
