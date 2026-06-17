"""tests/test_json_exporter.py — JSON 台账导出器单元测试。"""
import json
import os
import tempfile
import pytest
import sqlite3
from dataclasses import asdict

from src.data.database import init_db, insert_rejections, insert_rules
from src.output.json_exporter import (
    LedgerEntry,
    export_ledger,
    apply_filters,
    save_ledger_json,
    load_ledger_json,
    _build_ledger_entry,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def conn():
    """带合成数据的内存 SQLite 连接。"""
    conn = init_db(":memory:")

    # 插入拒付记录
    rejections = [
        {
            "date": "2025-01-15",
            "dept": "内科",
            "doctor": "张三",
            "item_code": "J001",
            "item_name": "阿司匹林",
            "quantity": 10,
            "price": 5.0,
            "amount": 50.0,
            "rejection_code": "E001",
            "rejection_reason": "限二级以上医院使用",
            "deduction_amount": 50.0,
            "mapped_item_name": "阿司匹林",
            "mapped_institution": "某三甲医院",
        },
        {
            "date": "2025-02-20",
            "dept": "外科",
            "doctor": "李四",
            "item_code": "J002",
            "item_name": "头孢唑啉",
            "quantity": 5,
            "price": 20.0,
            "amount": 100.0,
            "rejection_code": "E002",
            "rejection_reason": "超适应症用药",
            "deduction_amount": 100.0,
            "mapped_item_name": "头孢唑啉",
            "mapped_institution": "某三甲医院",
        },
        {
            "date": "2025-03-10",
            "dept": "内科",
            "doctor": "王五",
            "item_code": "J003",
            "item_name": "氯化钠注射液",
            "quantity": 100,
            "price": 1.0,
            "amount": 100.0,
            "rejection_code": "E003",
            "rejection_reason": "超出医保支付限额",
            "deduction_amount": 80.0,
            "mapped_item_name": "氯化钠注射液",
            "mapped_institution": "某三甲医院",
        },
    ]
    insert_rejections(conn, rejections)

    # 插入 match_results（_build_ledger_entry 依赖此表）
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS match_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rejection_id INTEGER NOT NULL,
            rule_id TEXT NOT NULL,
            rule_code TEXT,
            rejection_reason TEXT,
            matched_fields TEXT,
            deduction_amount REAL
        )
    """)
    cursor.execute("""
        INSERT INTO match_results (rejection_id, rule_id, rule_code, rejection_reason, matched_fields, deduction_amount)
        VALUES (1, 1, 'R001', '限二级以上医院使用', '{}', 50.0),
               (2, 2, 'R002', '超适应症用药', '{}', 100.0)
    """)
    conn.commit()

    # 插入规则
    rules = [
        {
            "code": "R001",
            "type": "hospital_level",
            "condition": "hospital_level < 3",
            "action": "reject",
            "rule_text": "限二级以上医院使用（医保支付限定）",
            "source": "《基本医疗保险药品支付范围》",
        },
        {
            "code": "R002",
            "type": "indication",
            "condition": "indication mismatch",
            "action": "reject",
            "rule_text": "超适应症用药不在医保支付范围",
            "source": "《基本医疗保险药品支付范围》",
        },
    ]
    insert_rules(conn, rules)

    yield conn
    conn.close()


# ---------------------------------------------------------------------------
# apply_filters tests
# ---------------------------------------------------------------------------

def test_apply_filters_no_filter(conn):
    entries = [
        LedgerEntry(id=1, date="2025-01-01", dept="内科", doctor="甲", item_name="药A",
                    quantity=1, amount=10.0, rejection_code="E001", rejection_reason="reason",
                    deduction_amount=5.0, classification="限医院级别", appeal_text="", matched_rule_text=""),
        LedgerEntry(id=2, date="2025-02-01", dept="外科", doctor="乙", item_name="药B",
                    quantity=2, amount=20.0, rejection_code="E002", rejection_reason="reason2",
                    deduction_amount=10.0, classification="超适应症", appeal_text="", matched_rule_text=""),
    ]
    result = apply_filters(entries, {})
    assert len(result) == 2


def test_apply_filters_date_from(conn):
    entries = [
        LedgerEntry(id=1, date="2025-01-01", dept="内科", doctor="甲", item_name="药A",
                    quantity=1, amount=10.0, rejection_code="E001", rejection_reason="reason",
                    deduction_amount=5.0, classification="限医院级别", appeal_text="", matched_rule_text=""),
        LedgerEntry(id=2, date="2025-02-01", dept="外科", doctor="乙", item_name="药B",
                    quantity=2, amount=20.0, rejection_code="E002", rejection_reason="reason2",
                    deduction_amount=10.0, classification="超适应症", appeal_text="", matched_rule_text=""),
    ]
    result = apply_filters(entries, {"date_from": "2025-01-15"})
    assert len(result) == 1
    assert result[0].id == 2


def test_apply_filters_date_to(conn):
    entries = [
        LedgerEntry(id=1, date="2025-01-01", dept="内科", doctor="甲", item_name="药A",
                    quantity=1, amount=10.0, rejection_code="E001", rejection_reason="reason",
                    deduction_amount=5.0, classification="限医院级别", appeal_text="", matched_rule_text=""),
        LedgerEntry(id=2, date="2025-02-01", dept="外科", doctor="乙", item_name="药B",
                    quantity=2, amount=20.0, rejection_code="E002", rejection_reason="reason2",
                    deduction_amount=10.0, classification="超适应症", appeal_text="", matched_rule_text=""),
    ]
    result = apply_filters(entries, {"date_to": "2025-01-15"})
    assert len(result) == 1
    assert result[0].id == 1


def test_apply_filters_dept(conn):
    entries = [
        LedgerEntry(id=1, date="2025-01-01", dept="内科", doctor="甲", item_name="药A",
                    quantity=1, amount=10.0, rejection_code="E001", rejection_reason="reason",
                    deduction_amount=5.0, classification="限医院级别", appeal_text="", matched_rule_text=""),
        LedgerEntry(id=2, date="2025-02-01", dept="外科", doctor="乙", item_name="药B",
                    quantity=2, amount=20.0, rejection_code="E002", rejection_reason="reason2",
                    deduction_amount=10.0, classification="超适应症", appeal_text="", matched_rule_text=""),
    ]
    result = apply_filters(entries, {"dept": "内科"})
    assert len(result) == 1
    assert result[0].dept == "内科"


def test_apply_filters_classification(conn):
    entries = [
        LedgerEntry(id=1, date="2025-01-01", dept="内科", doctor="甲", item_name="药A",
                    quantity=1, amount=10.0, rejection_code="E001", rejection_reason="reason",
                    deduction_amount=5.0, classification="限医院级别", appeal_text="", matched_rule_text=""),
        LedgerEntry(id=2, date="2025-02-01", dept="外科", doctor="乙", item_name="药B",
                    quantity=2, amount=20.0, rejection_code="E002", rejection_reason="reason2",
                    deduction_amount=10.0, classification="超适应症", appeal_text="", matched_rule_text=""),
    ]
    result = apply_filters(entries, {"classification": "超适应症"})
    assert len(result) == 1
    assert result[0].classification == "超适应症"


def test_apply_filters_combined(conn):
    entries = [
        LedgerEntry(id=1, date="2025-01-01", dept="内科", doctor="甲", item_name="药A",
                    quantity=1, amount=10.0, rejection_code="E001", rejection_reason="reason",
                    deduction_amount=5.0, classification="限医院级别", appeal_text="", matched_rule_text=""),
        LedgerEntry(id=2, date="2025-02-01", dept="内科", doctor="乙", item_name="药B",
                    quantity=2, amount=20.0, rejection_code="E002", rejection_reason="reason2",
                    deduction_amount=10.0, classification="超适应症", appeal_text="", matched_rule_text=""),
        LedgerEntry(id=3, date="2025-03-01", dept="外科", doctor="丙", item_name="药C",
                    quantity=3, amount=30.0, rejection_code="E003", rejection_reason="reason3",
                    deduction_amount=15.0, classification="超量使用", appeal_text="", matched_rule_text=""),
    ]
    result = apply_filters(entries, {"dept": "内科", "date_from": "2025-02-01"})
    assert len(result) == 1
    assert result[0].id == 2


# ---------------------------------------------------------------------------
# save_ledger_json / load_ledger_json tests
# ---------------------------------------------------------------------------

def test_save_and_load_ledger_json(conn):
    entry_dicts = [
        {
            "id": 1,
            "date": "2025-01-15",
            "dept": "内科",
            "doctor": "张三",
            "item_name": "阿司匹林",
            "quantity": 10,
            "amount": 50.0,
            "rejection_code": "E001",
            "rejection_reason": "限二级以上医院使用",
            "deduction_amount": 50.0,
            "classification": "限医院级别",
            "appeal_text": "建议申诉",
            "matched_rule_text": "限二级以上医院使用（医保支付限定）",
        },
    ]
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
        tmp_path = f.name

    try:
        # _entry_to_dict adds _exported_at; pass raw dicts
        save_ledger_json(entry_dicts, tmp_path)
        loaded = load_ledger_json(tmp_path)

        assert len(loaded) == 1
        assert loaded[0]["id"] == 1
        assert loaded[0]["dept"] == "内科"
        assert loaded[0]["classification"] == "限医院级别"
        assert "_exported_at" in loaded[0]  # 确认元字段存在
    finally:
        os.unlink(tmp_path)


# ---------------------------------------------------------------------------
# export_ledger integration test
# ---------------------------------------------------------------------------

def test_export_ledger(conn):
    """导出完整台账（无筛选）。"""
    ledger = export_ledger(conn)
    assert len(ledger) == 3
    ids = {e["id"] for e in ledger}
    assert ids == {1, 2, 3}
    for entry in ledger:
        assert "classification" in entry
        assert "matched_rule_text" in entry or entry["matched_rule_text"] == ""


def test_export_ledger_with_dept_filter(conn):
    """按科室筛选导出。"""
    ledger = export_ledger(conn, {"dept": "内科"})
    assert len(ledger) == 2  # 两条内科记录
    for entry in ledger:
        assert entry["dept"] == "内科"


def test_export_ledger_with_date_range(conn):
    """按日期范围筛选。"""
    ledger = export_ledger(conn, {"date_from": "2025-02-01", "date_to": "2025-02-28"})
    assert len(ledger) == 1
    assert ledger[0]["date"] == "2025-02-20"


def test_export_ledger_empty_db():
    """空数据库返回空列表。"""
    conn = init_db(":memory:")
    ledger = export_ledger(conn)
    assert ledger == []
    conn.close()
