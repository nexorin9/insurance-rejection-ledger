"""Drug and institution code mapping for rejection records."""
import csv
import logging
from pathlib import Path
from typing import Dict, Optional

from .parser import RejectionRecord

logger = logging.getLogger(__name__)


class DrugCodeMapper:
    """Maps drug codes to names from drug_codes.csv."""

    def __init__(self, csv_path: str | Path):
        self.path = Path(csv_path)
        self._code_to_name: Dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            logger.warning(f"Drug codes file not found: {self.path}")
            return
        with open(self.path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                code = row.get("code", "").strip()
                name = row.get("name", "").strip()
                if code:
                    self._code_to_name[code] = name

    def get_name(self, code: str) -> Optional[str]:
        """Look up drug name by code. Returns None if not found."""
        return self._code_to_name.get(code.strip())

    def get_name_or_unknown(self, code: str) -> str:
        """Look up drug name, returning '未知_药品' if not found."""
        name = self.get_name(code)
        if name is None:
            return unknown_code_handler(code, "药品")
        return name


class InstitutionMapper:
    """Maps institution codes to names from institutions.csv."""

    def __init__(self, csv_path: str | Path):
        self.path = Path(csv_path)
        self._code_to_name: Dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            logger.warning(f"Institution codes file not found: {self.path}")
            return
        with open(self.path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                code = row.get("code", "").strip()
                name = row.get("name", "").strip()
                if code:
                    self._code_to_name[code] = name

    def get_name(self, code: str) -> Optional[str]:
        """Look up institution name by code. Returns None if not found."""
        return self._code_to_name.get(code.strip())

    def get_name_or_unknown(self, code: str) -> str:
        """Look up institution name, returning '未知_机构' if not found."""
        name = self.get_name(code)
        if name is None:
            return unknown_code_handler(code, "机构")
        return name


def unknown_code_handler(code: str, code_type: str) -> str:
    """
    Handle unknown codes by returning a placeholder string and logging a warning.
    """
    placeholder = f"未知_{code_type}"
    logger.warning(f"Unknown {code_type} code encountered: {code!r} → {placeholder}")
    return placeholder


def map_record(
    record: RejectionRecord,
    drug_mapper: DrugCodeMapper,
    institution_mapper: InstitutionMapper,
) -> RejectionRecord:
    """
    Enrich a RejectionRecord with drug name and institution name
    based on the item_code and dept fields.
    """
    # Map item_code to drug name
    if record.item_code:
        drug_name = drug_mapper.get_name(record.item_code)
        if drug_name:
            record.item_name = drug_name
        else:
            unknown_code_handler(record.item_code, "药品")
    return record
