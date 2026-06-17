"""CSV parsing and field normalization for rejection records."""
import csv
import logging
from dataclasses import dataclass, field
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import List, Optional, Dict, Any

logger = logging.getLogger(__name__)


@dataclass
class RejectionRecord:
    """Standardized rejection record data class."""
    date: date
    dept: str
    doctor: str
    item_code: str
    item_name: str
    quantity: int
    price: Decimal
    amount: Decimal
    rejection_code: str
    rejection_reason: str
    deduction_amount: Decimal
    _warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "date": self.date.isoformat() if isinstance(self.date, date) else str(self.date),
            "dept": self.dept,
            "doctor": self.doctor,
            "item_code": self.item_code,
            "item_name": self.item_name,
            "quantity": self.quantity,
            "price": str(self.price),
            "amount": str(self.amount),
            "rejection_code": self.rejection_code,
            "rejection_reason": self.rejection_reason,
            "deduction_amount": str(self.deduction_amount),
            "_warnings": self._warnings,
        }


class CSVFileReader:
    """Reads CSV files and returns rows as DictReader."""

    def __init__(self, encoding: str = "utf-8"):
        self.encoding = encoding

    def read(self, csv_path: str | Path) -> List[Dict[str, str]]:
        path = Path(csv_path)
        if not path.exists():
            raise FileNotFoundError(f"CSV file not found: {csv_path}")

        with open(path, newline="", encoding=self.encoding) as f:
            reader = csv.DictReader(f)
            return list(reader)


def _normalize_date(value: str) -> date:
    """Convert string to date object. Supports YYYY-MM-DD, YYYY/MM/DD, MM-DD-YYYY."""
    value = value.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m-%d-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    # Fallback: parse as-is and return today's year prefix attempt
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except Exception:
        raise ValueError(f"Unable to parse date: {value}")


def _normalize_decimal(value: str) -> Decimal:
    """Convert string to Decimal, treating empty/None as zero."""
    if value is None or str(value).strip() == "":
        return Decimal("0")
    try:
        return Decimal(str(value).strip())
    except InvalidOperation:
        raise ValueError(f"Invalid decimal value: {value}")


def _normalize_int(value: str) -> int:
    """Convert string to int, treating empty/None as 0."""
    if value is None or str(value).strip() == "":
        return 0
    try:
        return int(str(value).strip())
    except ValueError:
        raise ValueError(f"Invalid integer value: {value}")


def field_normalizer(row: Dict[str, str]) -> Dict[str, str]:
    """Normalize field names and strip whitespace."""
    # Map incoming CSV headers to standard field names
    FIELD_MAP = {
        "date": "date",
        "dept": "dept",
        "department": "dept",
        "doctor": "doctor",
        "item_code": "item_code",
        "itemcode": "item_code",
        "item_name": "item_name",
        "itemname": "item_name",
        "quantity": "quantity",
        "price": "price",
        "amount": "amount",
        "rejection_code": "rejection_code",
        "rejectioncode": "rejection_code",
        "rejection_reason": "rejection_reason",
        "rejectionreason": "rejection_reason",
        "deduction_amount": "deduction_amount",
        "deductionamount": "deduction_amount",
    }
    normalized = {}
    for k, v in row.items():
        key = k.strip().lower()
        mapped = FIELD_MAP.get(key, key)
        normalized[mapped] = v.strip() if v else ""
    return normalized


def validate_record(record: RejectionRecord) -> bool:
    """Check required fields; log warnings for missing values."""
    valid = True
    if not record.rejection_code:
        record._warnings.append("Missing required field: rejection_code")
        valid = False
    if not record.rejection_reason:
        record._warnings.append("Missing required field: rejection_reason")
        valid = False
    return valid


def parse_rejections(csv_path: str | Path) -> List[RejectionRecord]:
    """
    Full parsing pipeline: read CSV → normalize fields → convert types → validate.
    Returns list of RejectionRecord objects.
    """
    reader = CSVFileReader()
    rows = reader.read(csv_path)

    records: List[RejectionRecord] = []
    for rownum, row in enumerate(rows, start=2):
        try:
            normalized = field_normalizer(row)

            rec = RejectionRecord(
                date=_normalize_date(normalized.get("date", "")),
                dept=normalized.get("dept", ""),
                doctor=normalized.get("doctor", ""),
                item_code=normalized.get("item_code", ""),
                item_name=normalized.get("item_name", ""),
                quantity=_normalize_int(normalized.get("quantity", "")),
                price=_normalize_decimal(normalized.get("price", "")),
                amount=_normalize_decimal(normalized.get("amount", "")),
                rejection_code=normalized.get("rejection_code", ""),
                rejection_reason=normalized.get("rejection_reason", ""),
                deduction_amount=_normalize_decimal(normalized.get("deduction_amount", "")),
            )

            is_valid = validate_record(rec)
            if rec._warnings:
                for w in rec._warnings:
                    logger.warning(f"Row {rownum}: {w}")

            records.append(rec)
        except Exception as e:
            logger.error(f"Row {rownum}: parse error — {e}")
            continue

    return records
