"""Unit tests for CSV parser and field normalization."""
import csv
import tempfile
from pathlib import Path
from decimal import Decimal

import pytest

from src.data.parser import (
    CSVFileReader,
    RejectionRecord,
    field_normalizer,
    validate_record,
    parse_rejections,
    _normalize_date,
    _normalize_decimal,
    _normalize_int,
)


class TestNormalizeDecimal:
    def test_valid_decimal(self):
        assert _normalize_decimal("123.45") == Decimal("123.45")

    def test_empty_string_returns_zero(self):
        assert _normalize_decimal("") == Decimal("0")

    def test_none_returns_zero(self):
        assert _normalize_decimal(None) == Decimal("0")

    def test_whitespace_returns_zero(self):
        assert _normalize_decimal("   ") == Decimal("0")

    def test_invalid_raises(self):
        with pytest.raises(ValueError):
            _normalize_decimal("not-a-number")


class TestNormalizeInt:
    def test_valid_int(self):
        assert _normalize_int("42") == 42

    def test_empty_returns_zero(self):
        assert _normalize_int("") == 0

    def test_none_returns_zero(self):
        assert _normalize_int(None) == 0


class TestNormalizeDate:
    def test_iso_format(self):
        assert _normalize_date("2025-01-15") is not None

    def test_slash_format(self):
        assert _normalize_date("2025/01/15") is not None

    def test_invalid_raises(self):
        with pytest.raises(ValueError):
            _normalize_date("not-a-date")


class TestFieldNormalizer:
    def test_standard_fields_pass_through(self):
        row = {"date": "2025-01-01", "dept": "内科", "doctor": "张三",
               "item_code": "A001", "item_name": "药品A", "quantity": "10",
               "price": "5.00", "amount": "50.00", "rejection_code": "E001",
               "rejection_reason": "限医院级别", "deduction_amount": "10.00"}
        norm = field_normalizer(row)
        assert norm["date"] == "2025-01-01"
        assert norm["dept"] == "内科"
        assert norm["rejection_code"] == "E001"

    def test_lowercase_mapping(self):
        row = {"DATE": "2025-01-01", "DEPT": "外科"}
        norm = field_normalizer(row)
        assert "date" in norm

    def test_alternate_keys_mapped(self):
        row = {"itemcode": "A001", "itemname": "药品A", "rejectioncode": "E001"}
        norm = field_normalizer(row)
        assert norm["item_code"] == "A001"
        assert norm["item_name"] == "药品A"
        assert norm["rejection_code"] == "E001"


class TestValidateRecord:
    def test_valid_record(self):
        rec = RejectionRecord(
            date=None, dept="内科", doctor="张三", item_code="A001",
            item_name="药品A", quantity=10, price=Decimal("5.0"),
            amount=Decimal("50.0"), rejection_code="E001",
            rejection_reason="限医院级别", deduction_amount=Decimal("10.0")
        )
        assert validate_record(rec) is True
        assert rec._warnings == []

    def test_missing_rejection_code(self):
        rec = RejectionRecord(
            date=None, dept="内科", doctor="张三", item_code="A001",
            item_name="药品A", quantity=10, price=Decimal("5.0"),
            amount=Decimal("50.0"), rejection_code="",
            rejection_reason="限医院级别", deduction_amount=Decimal("10.0")
        )
        assert validate_record(rec) is False
        assert any("rejection_code" in w for w in rec._warnings)

    def test_missing_rejection_reason(self):
        rec = RejectionRecord(
            date=None, dept="内科", doctor="张三", item_code="A001",
            item_name="药品A", quantity=10, price=Decimal("5.0"),
            amount=Decimal("50.0"), rejection_code="E001",
            rejection_reason="", deduction_amount=Decimal("10.0")
        )
        assert validate_record(rec) is False
        assert any("rejection_reason" in w for w in rec._warnings)


class TestCSVFileReader:
    def test_read_valid_csv(self):
        with tempfile.NamedTemporaryFile(mode="w", newline="", suffix=".csv", delete=False, encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["date", "dept", "rejection_code"])
            writer.writeheader()
            writer.writerow({"date": "2025-01-01", "dept": "内科", "rejection_code": "E001"})
            f.flush()
            path = f.name

        reader = CSVFileReader()
        rows = reader.read(path)
        assert len(rows) == 1
        assert rows[0]["date"] == "2025-01-01"
        Path(path).unlink()

    def test_read_missing_file_raises(self):
        reader = CSVFileReader()
        with pytest.raises(FileNotFoundError):
            reader.read("/nonexistent/path/file.csv")


class TestParseRejections:
    def test_parse_valid_csv(self, tmp_path):
        csv_file = tmp_path / "rejections.csv"
        with open(csv_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=[
                "date", "dept", "doctor", "item_code", "item_name",
                "quantity", "price", "amount", "rejection_code",
                "rejection_reason", "deduction_amount"
            ])
            writer.writeheader()
            writer.writerow({
                "date": "2025-01-15", "dept": "内科", "doctor": "李四",
                "item_code": "P001", "item_name": "头孢克洛",
                "quantity": "10", "price": "8.50", "amount": "85.00",
                "rejection_code": "E001", "rejection_reason": "限二级以上医院使用",
                "deduction_amount": "20.00"
            })

        records = parse_rejections(csv_file)
        assert len(records) == 1
        rec = records[0]
        assert rec.dept == "内科"
        assert rec.item_code == "P001"
        assert rec.quantity == 10
        assert rec.price == Decimal("8.50")
        assert rec.amount == Decimal("85.00")
        assert rec.deduction_amount == Decimal("20.00")
        assert rec.rejection_code == "E001"
        assert validate_record(rec) is True

    def test_parse_missing_field_warning(self, tmp_path):
        csv_file = tmp_path / "rejections.csv"
        with open(csv_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=[
                "date", "dept", "doctor", "item_code", "item_name",
                "quantity", "price", "amount", "rejection_code",
                "rejection_reason", "deduction_amount"
            ])
            writer.writeheader()
            writer.writerow({
                "date": "2025-01-15", "dept": "内科", "doctor": "李四",
                "item_code": "P001", "item_name": "头孢克洛",
                "quantity": "10", "price": "8.50", "amount": "85.00",
                "rejection_code": "",  # missing
                "rejection_reason": "限二级以上医院使用",
                "deduction_amount": "20.00"
            })

        records = parse_rejections(csv_file)
        assert len(records) == 1
        assert records[0].rejection_code == ""
        assert any("rejection_code" in w for w in records[0]._warnings)

    def test_parse_amount_decimal_conversion(self, tmp_path):
        csv_file = tmp_path / "rejections.csv"
        with open(csv_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=[
                "date", "dept", "doctor", "item_code", "item_name",
                "quantity", "price", "amount", "rejection_code",
                "rejection_reason", "deduction_amount"
            ])
            writer.writeheader()
            writer.writerow({
                "date": "2025-01-15", "dept": "内科", "doctor": "李四",
                "item_code": "P001", "item_name": "头孢克洛",
                "quantity": "5", "price": "12.345", "amount": "61.725",
                "rejection_code": "E002", "rejection_reason": "超适应症",
                "deduction_amount": "15.50"
            })

        records = parse_rejections(csv_file)
        rec = records[0]
        assert rec.price == Decimal("12.345")
        assert rec.amount == Decimal("61.725")
        assert rec.deduction_amount == Decimal("15.50")

    def test_rejection_record_to_dict(self):
        from datetime import date
        rec = RejectionRecord(
            date=date(2025, 1, 15), dept="内科", doctor="李四",
            item_code="P001", item_name="头孢克洛", quantity=5,
            price=Decimal("12.345"), amount=Decimal("61.725"),
            rejection_code="E002", rejection_reason="超适应症",
            deduction_amount=Decimal("15.50")
        )
        d = rec.to_dict()
        assert d["dept"] == "内科"
        assert d["quantity"] == 5
        assert d["price"] == "12.345"
