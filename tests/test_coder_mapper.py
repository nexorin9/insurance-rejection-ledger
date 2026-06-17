"""Unit tests for coder_mapper module."""
import sys
import os
from pathlib import Path
from decimal import Decimal
from datetime import date

# Ensure src is on path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from data.coder_mapper import (
    DrugCodeMapper,
    InstitutionMapper,
    unknown_code_handler,
    map_record,
)
from data.parser import RejectionRecord


DATA_DIR = Path(__file__).parent.parent / "data"


class TestDrugCodeMapper:
    """Tests for DrugCodeMapper."""

    def test_load_drug_codes(self):
        mapper = DrugCodeMapper(DATA_DIR / "drug_codes.csv")
        assert mapper.get_name("E001-001") == "注射用盐酸胺碘酮"
        assert mapper.get_name("E002-002") == "吉非替尼片"
        assert mapper.get_name("E003-005") == "依托泊苷注射液"

    def test_get_unknown_drug(self):
        mapper = DrugCodeMapper(DATA_DIR / "drug_codes.csv")
        assert mapper.get_name("UNKNOWN-CODE") is None

    def test_get_name_or_unknown_known(self):
        mapper = DrugCodeMapper(DATA_DIR / "drug_codes.csv")
        assert mapper.get_name_or_unknown("E001-001") == "注射用盐酸胺碘酮"

    def test_missing_file(self):
        mapper = DrugCodeMapper(DATA_DIR / "nonexistent.csv")
        assert mapper.get_name("E001-001") is None


class TestInstitutionMapper:
    """Tests for InstitutionMapper."""

    def test_load_institution_codes(self):
        mapper = InstitutionMapper(DATA_DIR / "institutions.csv")
        assert mapper.get_name("H001") == "市中心医院"
        assert mapper.get_name("H005") == "县医院"
        assert mapper.get_name("P001") == "市医保定点零售药店A"

    def test_get_unknown_institution(self):
        mapper = InstitutionMapper(DATA_DIR / "institutions.csv")
        assert mapper.get_name("UNKNOWN-H") is None

    def test_get_name_or_unknown_known(self):
        mapper = InstitutionMapper(DATA_DIR / "institutions.csv")
        assert mapper.get_name_or_unknown("H001") == "市中心医院"

    def test_missing_file(self):
        mapper = InstitutionMapper(DATA_DIR / "nonexistent.csv")
        assert mapper.get_name("H001") is None


class TestUnknownCodeHandler:
    """Tests for unknown_code_handler."""

    def test_returns_placeholder(self, caplog):
        result = unknown_code_handler("BAD001", "药品")
        assert result == "未知_药品"
        # Warning should be logged
        assert any("BAD001" in r.message for r in caplog.records)


class TestMapRecord:
    """Tests for map_record function."""

    def test_map_record_fills_drug_name(self):
        mapper = DrugCodeMapper(DATA_DIR / "drug_codes.csv")
        inst_mapper = InstitutionMapper(DATA_DIR / "institutions.csv")
        record = RejectionRecord(
            date=date(2024, 1, 15),
            dept="H001",
            doctor="张三",
            item_code="E001-001",
            item_name="",  # initially empty
            quantity=1,
            price=Decimal("128.50"),
            amount=Decimal("128.50"),
            rejection_code="R001",
            rejection_reason="限医院级别",
            deduction_amount=Decimal("50.00"),
        )
        result = map_record(record, mapper, inst_mapper)
        assert result.item_name == "注射用盐酸胺碘酮"

    def test_map_record_unknown_item_code(self, caplog):
        mapper = DrugCodeMapper(DATA_DIR / "drug_codes.csv")
        inst_mapper = InstitutionMapper(DATA_DIR / "institutions.csv")
        record = RejectionRecord(
            date=date(2024, 1, 15),
            dept="H001",
            doctor="张三",
            item_code="BAD-ITEM",
            item_name="",
            quantity=1,
            price=Decimal("10.00"),
            amount=Decimal("10.00"),
            rejection_code="R001",
            rejection_reason="测试",
            deduction_amount=Decimal("0"),
        )
        result = map_record(record, mapper, inst_mapper)
        # item_name stays empty since the code is unknown
        assert result.item_name == ""
        # Warning should be logged
        assert any("BAD-ITEM" in r.message for r in caplog.records)
