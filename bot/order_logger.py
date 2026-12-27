"""Module luu log don hang da gui Telegram.

Luu vao file CSV theo ngay: orders_log_YYYY-MM-DD.csv
Cac cot: Ngay | So Thu Tu | Loai Shop | Ma Don Hang | Ten San Pham | So Luong
- Ngay: DD/MM/YYYY theo mui gio Asia/Ho_Chi_Minh
- So Thu Tu: reset ve #1 theo tung ngay (dinh dang #1, #2, ...)
- Loai Shop: "Tiktok Shop" hoac "Shopee Shop"
- Ma Don Hang: ten file PDF dinh kem
- Ten San Pham: SKU (Tiktok) hoac Ten san pham (Shopee)
- So Luong: so luong / Q'ty

Luu utf-8-sig (co BOM) de mo Excel khong loi font.
Ghi atom (viet file tam, doi ten) va chong ghi trung khi retry.
Doc config.json tu dia o moi lan ghi (khong bo nho), de GUI thay doi
thu muc log co hieu luc ngay lap tuc cung bot polling.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover - Python < 3.9 fallback
    ZoneInfo = None  # type: ignore

logger = logging.getLogger(__name__)

APP_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOG_DIR = APP_ROOT / "logs" / "orders"
LOCAL_TZ_NAME = "Asia/Ho_Chi_Minh"
CONFIG_PATH = Path(os.getenv("BOT_CONFIG_PATH", APP_ROOT / "config.json"))

SHOP_LABEL_TIKTOK = "Tiktok Shop"
SHOP_LABEL_SHOPEE = "Shopee Shop"

CSV_COLUMNS = ["Ngay", "So Thu Tu", "Loai Shop", "Ma Don Hang", "Ten San Pham", "So Luong"]


def _local_now() -> datetime:
    """Tra ve thoi gian hien tai theo mui gio Asia/Ho_Chi_Minh."""
    if ZoneInfo is not None:
        try:
            return datetime.now(ZoneInfo(LOCAL_TZ_NAME))
        except Exception:
            pass
    return datetime.now()


def _today_str() -> str:
    return _local_now().strftime("%d/%m/%Y")


def _today_iso() -> str:
    return _local_now().strftime("%Y-%m-%d")


def _shop_label(source: str, source_label: str) -> str:
    """Map source/source_label sang 'Tiktok Shop' hoac 'Shopee Shop'."""
    s = (source or "").lower()
    sl = (source_label or "").lower()
    if "tiktok" in s or "tiktok" in sl:
        return SHOP_LABEL_TIKTOK
    if "shopee" in s or "shopee" in sl:
        return SHOP_LABEL_SHOPEE
    # Fallback dap an theo source_label co san
    if source_label == "Tiktok Shop":
        return SHOP_LABEL_TIKTOK
    if source_label == "Shopee Shop":
        return SHOP_LABEL_SHOPEE
    return "Chua xac dinh"


def _clean_product_name(value: str) -> str:
    """Làm sạch tên sản phẩm: strip, loại bỏ '||', '|' ở đầu/cuối, khoảng trắng dư.

    KHÔNG cắt theo dấu chấm '.' hay dấu cách.
    Noi lai cac dong bi biet ngang (line-wrap) tu PDF thanh mot chuoi lien thuc.
    Noi lienn cac munci chu bi tach khoang o giua hai am thanh Viet (vd: "C.Ch óng" -> "C.Chóng", "C.Chó ng" -> "C.Chóng")
    ma khong noi lienn cac tu khac nhau (vd: "15 Cái", "+ 5m", "5m Dây", "điện thoại").
    """
    if not value:
        return ""
    name = str(value).strip()
    # Loại bỏ '||' và '|' ở đầu chuỗi (moi lan lap bo mot ki tu '|')
    while name.startswith("||") or name.startswith("|"):
        name = name[1:].strip()
    # Loại bỏ '||' và '|' ở cuối chuỗi
    while name.endswith("||") or name.endswith("|"):
        name = name[:-1].strip()
    # Gom tat ca khoang trang trang trong chuoi (bao gom \n, \t, \r) thanh mot khoang trang.
    name = " ".join(name.split())

    # Noi cac munci chu bi tach bo boi line-wrap PDF:
    # Pattern 1: nguyen am co dau + khoang trang + phu am cuoi (1-3 ky tu)
    # Vi du: "C.Chó ng" -> "C.Chóng", "C.Chó ng 4Cánh" -> "C.Chóng 4Cánh"
    # KHONG noi neu phan sau la mot tu nguyen am (vd: "Số Lượng" -> giu nguyen)
    _VI_TONE_VOWELS = "àáảãạâầấẩẫậăằắẳẵặeéèẻẽẹêềếểễệiíìỉĩịoóòõọôồốổỗộơờớởỡợuúùủũụưừứửữựyýỳỷỹỵÀÁẢÃẠÂẦẤẨẪẬĂẰẮẲẴẶEÉÈẺẼẸÊỀẾỂỄỆIÍÌỈĨỊOÓÒỎÕỌÔỐỐỔỘƠỜỚỞỢUÚÙỦŨỤƯỪỨỬỮỰYÝỲỶỸỴ"
    _VI_CONSONANTS = "bcdfghjklmnpqrstvwxyzBCDFGHJKLMNPQRSTVWXYZ"
    pattern1 = "([{}]) ([{}]{{1,3}})(?=\\s|$|[,.;:]|\\d)".format(_VI_TONE_VOWELS, _VI_CONSONANTS)
    name = re.sub(pattern1, r"\1\2", name)
    # Pattern 2: phu am cuoi (2-3 ky tu) + khoang trang + nguyen am co dau
    # Vi du: "C.Ch óng" -> "C.Chóng", "C.Ch óng 4Cánh" -> "C.Chóng 4Cánh"
    pattern2 = "([{c}]{{2,3}}) ([{tv}][a-z]{{0,2}})(?=\\s|$|[,.;:]|\\d)".format(c=_VI_CONSONANTS, tv=_VI_TONE_VOWELS)
    name = re.sub(pattern2, r"\1\2", name)

    return name.strip()


def _extract_name_from_raw_line(raw_line: str) -> str:
    """Trich toan bo ten san pham tu raw_line cua Shopee.

    Lay tu sau '||' den het chuoi (hoac den ', SL:' / 'SL:' neu co).
    Neu khong co '||', lay toan bo dong va cat tai ', SL:' / 'SL:' neu co.
    KHONG cắt theo dấu chấm '.' hay dấu cách.
    """
    if not raw_line:
        return ""
    raw_line = raw_line.strip()
    pipe_idx = raw_line.find("||")
    if pipe_idx != -1:
        after_pipe = raw_line[pipe_idx + 2:].strip()
    else:
        after_pipe = raw_line
    # Cat tai ', SL:' hoac 'SL:' neu co (chuoi so luong sau ten san pham)
    for marker in (", SL:", "SL:"):
        idx = after_pipe.find(marker)
        if idx != -1:
            after_pipe = after_pipe[:idx].strip()
            break
    return after_pipe.strip()


def _product_name(row: dict, source: str) -> str:
    """Lay ten san pham tu row: SKU cho Tiktok, Ten SP cho Shopee.

    Tiktok: ưu tiên SKU, sau đó product_name. Shopee: ưu tiên raw_line
    (co toan bo thong tin), sau đó ten_san_pham, product_name, cuoi cung sku.
    Luon lam sạch ky tu '||' thua o dau/cuoi. KHONG cat theo dau cham '.'.
    """
    s = (source or "").lower()

    if "tiktok" in s:
        # Tiktok: ưu tiên SKU, fallback product_name
        sku = (row.get("sku") or "").strip()
        if sku:
            return _clean_product_name(sku)
        name = (row.get("product_name") or "").strip()
        if name:
            return _clean_product_name(name)
        return ""
    # Shopee hoac unknown: thu raw_line dau (co the chua toan bo thong tin),
    # sau do ten_san_pham, product_name, cuoi cung sku
    raw_line = row.get("raw_line", "") or ""
    if raw_line:
        extracted = _extract_name_from_raw_line(raw_line)
        if extracted:
            return _clean_product_name(extracted)
    name = (row.get("ten_san_pham") or "").strip()
    if name:
        return _clean_product_name(name)
    name = (row.get("product_name") or "").strip()
    if name:
        return _clean_product_name(name)
    sku = (row.get("sku") or "").strip()
    if sku:
        return _clean_product_name(sku)
    return ""


def _quantity(row: dict) -> str:
    """Lay so luong tu row."""
    qty = (row.get("qty") or "").strip()
    if qty:
        return qty
    # Thử các khóa biến thể
    for key in ("q'ty", "qty_total", "quantity", "so_luong"):
        v = (row.get(key) or "").strip()
        if v:
            return v
    return ""


def _resolve_log_dir(order_log_dir: Optional[str]) -> Path:
    """Resolve duong dan luu log (tuong doi -> PROJECT_ROOT)."""
    if not order_log_dir:
        return DEFAULT_LOG_DIR
    p = Path(order_log_dir)
    if not p.is_absolute():
        p = APP_ROOT / p
    return p


class OrderLogger:
    """Luu log don hang da gui thanh cong len Telegram."""

    def __init__(self, config: Optional[dict] = None):
        # config duoc bo qua (co the truyen de thuan tien), nhung _load_settings()
        # luon doc config.json tu dia o moi lan goi de dong bo voi GUI.
        self.config = config or {}
        self._load_settings()
        self._today_iso_cache = _today_iso()

    def _load_settings_from_disk(self) -> dict:
        """Doc config.json tu dia o (utf-8-sig), tra ve dict hoac {} neu loi."""
        try:
            if CONFIG_PATH.exists():
                with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
                    return json.load(f)
        except Exception as exc:  # noqa: BLE001
            logger.warning("OrderLogger: khong doc duoc config.json: %s", exc)
        return {}

    def _load_settings(self) -> None:
        """Nap lai cau hinh tu config.json o dia (khong bo nho in-memory).

        Ham nay duoc goi truoc moi lan ghi log, de GUI thay doi thu muc log
        co hieu luc ngay lap tuc cung bot polling.
        """
        disk_cfg = self._load_settings_from_disk()

        # Xay dựng merged config: bat dau tu config truyen vao (neu la dict
        # hoac co phuong thuc .get()), sau do ghi de bang gia tri tu disk.
        merged: dict = {}
        cfg = self.config or {}
        if hasattr(cfg, "get"):
            # AppConfig hoac cac doi tuong co phuong thuc .get()
            for key in ("order_log_enabled", "order_log_dir"):
                merged[key] = cfg.get(key)
        elif isinstance(cfg, dict):
            merged.update(cfg)
        merged.update(disk_cfg)  # Disk co uu tien cao nhat

        self.enabled = bool(merged.get("order_log_enabled", True))
        raw_dir = merged.get("order_log_dir", "")
        self.log_dir = _resolve_log_dir(raw_dir)
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("OrderLogger: khong tao duoc thu muc log: %s", exc)

        # Log duong dan thu muc thuc het dang de de xac minh
        logger.info(
            "OrderLogger: cau hinh log_dir=%s, enabled=%s",
            str(self.log_dir), self.enabled,
        )

    def reload_settings(self) -> None:
        """Cong khai: nap lai cau hinh tu config.json o dia (de ap dung ngay lap tuc)."""
        self._load_settings()

    def _log_file_path(self, date_iso: str) -> Path:
        return self.log_dir / f"orders_log_{date_iso}.csv"

    def _read_existing_rows(self, path: Path) -> list[list[str]]:
        """Doc cac dong da co trong file CSV (neu co)."""
        if not path.exists():
            return []
        rows: list[list[str]] = []
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f)
                header = next(reader, None)
                if header is None:
                    return []
                for row in reader:
                    if row:
                        rows.append(row)
        except Exception as exc:  # noqa: BLE001
            logger.warning("OrderLogger: khong doc file cu: %s", exc)
        return rows

    def _atomic_write(self, path: Path, rows: list[list[str]]) -> None:
        """Ghi atom: viet file tam, sau doi ten."""
        tmp_fd, tmp_path = tempfile.mkstemp(dir=str(self.log_dir), suffix=".tmp")
        try:
            with os.fdopen(tmp_fd, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(CSV_COLUMNS)
                for row in rows:
                    writer.writerow(row)
            os.replace(tmp_path, path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def _get_next_stt(self, date_iso: str) -> int:
        """Lay STT tiep theo cho ngay (doc tu file CSV hien tai, khong bo nho tang dan).

        Chi tang STT khi thuc viet mot dong moi, khong tang neu bi skip/dedup.
        """
        path = self._log_file_path(date_iso)
        existing = self._read_existing_rows(path)
        return len(existing) + 1

    def _is_duplicate(self, path: Path, order_name: str, product_name: str, qty: str) -> bool:
        """Kiem tra don hang da co trong file chua (chong ghi trung retry)."""
        existing = self._read_existing_rows(path)
        for row in existing:
            if len(row) >= 6 and row[3] == order_name and row[4] == product_name and row[5] == qty:
                return True
        return False

    def log_order(self, result: Any) -> bool:
        """Luu log don hang neu da gui thanh cong.

        Tra ve True neu da ghi (hoac bo qua duoc chap nhan), False neu loi.
        Khong lam sao luong gui Telegram (bo khung try/except).
        """
        self.reload_settings()

        if not self.enabled:
            logger.info(
                "OrderLogger: bo qua gui log (ly do: order_log_enabled=False), "
                "file=%s",
                getattr(result, "file_name", ""),
            )
            return True

        try:
            today_iso = _today_iso()
            if today_iso != self._today_iso_cache:
                # Ngay moi -> reset STT cache (khong con can vi tinh tu file)
                self._today_iso_cache = today_iso

            file_name = getattr(result, "file_name", "") or ""
            source = getattr(result, "source", "") or ""
            source_label = getattr(result, "source_label", "") or ""
            rows = getattr(result, "rows", []) or []

            shop = _shop_label(source, source_label)

            path = self._log_file_path(today_iso)

            # Neu co nhieu hang -> ghi tung dong, tang STT
            if rows:
                written_count = 0
                for row in rows:
                    product_name = _product_name(row, source)
                    qty = _quantity(row)
                    if self._is_duplicate(path, file_name, product_name, qty):
                        logger.info(
                            "OrderLogger: bo qua ghi trung lap, file=%s, sp=%s, qty=%s",
                            file_name, product_name, qty,
                        )
                        continue
                    stt = self._get_next_stt(today_iso)
                    row_data = [
                        _today_str(),
                        f"#{stt}",
                        shop,
                        file_name,
                        product_name,
                        qty,
                    ]
                    existing = self._read_existing_rows(path)
                    existing.append(row_data)
                    self._atomic_write(path, existing)
                    written_count += 1
                logger.info(
                    "OrderLogger: da ghi %d dong don hang vao %s (file=%s, shop=%s)",
                    written_count, path, file_name, shop,
                )
                return True
            else:
                # Khong co hang -> ghi 1 dong trong
                if self._is_duplicate(path, file_name, "", ""):
                    logger.info(
                        "OrderLogger: bo qua ghi trung lap (khong co hang), file=%s",
                        file_name,
                    )
                    return True
                stt = self._get_next_stt(today_iso)
                row_data = [
                    _today_str(),
                    f"#{stt}",
                    shop,
                    file_name,
                    "",
                    "",
                ]
                existing = self._read_existing_rows(path)
                existing.append(row_data)
                self._atomic_write(path, existing)
                logger.info(
                    "OrderLogger: da ghi 1 dong don hang vao %s (file=%s, shop=%s, khong co hang)",
                    path, file_name, shop,
                )
                return True
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "OrderLogger: loi ghi log don hang (file=%s, path=%s): %s",
                getattr(result, "file_name", ""),
                self._log_file_path(_today_iso()),
                exc,
            )
            return False
