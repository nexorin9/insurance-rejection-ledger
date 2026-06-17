"""Unit tests for database.py - SQLite initialization and CRUD operations."""
import pytest
import os
import sqlite3
from src.data.database import (
    init_db, insert_rejections, insert_rules,
    get_rejection_by_id, get_all_rejections,
    save_appeal_record, get_appeal_by_rejection_id,
    delete_all_rejections, delete_all_rules,
)


@pytest.fixture
def db_conn(tmp_path):
    """Create a temporary database for testing."""
    db_path = str(tmp_path / "test_ledger.db")
    conn = init_db(db_path)
    yield conn
    conn.close()
    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.fixture
def sample_rejection():
    return {
        "date": "2025-01-15",
        "dept": "心内科",
        "doctor": "张医生",
        "item_code": "D001",
        "item_name": "阿司匹林肠溶片",
        "quantity": 30,
        "price": 0.5,
        "amount": 15.0,
        "rejection_code": "E001",
        "rejection_reason": "限二级以上医院使用",
        "deduction_amount": 15.0,
        "mapped_item_name": "阿司匹林肠溶片",
        "mapped_institution": "某三甲医院",
    }


@pytest.fixture
def sample_rule():
    return {
        "code": "R001",
        "type": "限医院级别",
        "condition": '{"field": "dept", "operator": "==", "value": "三级"}',
        "action": "rejection",
        "rule_text": "仅限二级以上医院使用",
        "source": "医保目录2024版",
    }


def test_init_db_creates_tables(db_conn):
    """Test that init_db creates all three tables."""
    cursor = db_conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = {row[0] for row in cursor.fetchall()}
    assert "rejections" in tables
    assert "rules" in tables
    assert "appeal_records" in tables


def test_insert_rejections_single(db_conn, sample_rejection):
    """Test inserting a single rejection record."""
    count = insert_rejections(db_conn, [sample_rejection])
    assert count == 1

    cursor = db_conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM rejections")
    assert cursor.fetchone()[0] == 1


def test_insert_rejections_multiple(db_conn, sample_rejection):
    """Test inserting multiple rejection records."""
    records = [sample_rejection.copy() for _ in range(5)]
    for i, rec in enumerate(records):
        rec["item_code"] = f"D{i:03d}"
    count = insert_rejections(db_conn, records)
    assert count == 5


def test_insert_rules(db_conn, sample_rule):
    """Test inserting insurance rules."""
    count = insert_rules(db_conn, [sample_rule])
    assert count == 1

    cursor = db_conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM rules")
    assert cursor.fetchone()[0] == 1


def test_insert_rules_duplicate_ignores(db_conn, sample_rule):
    """Test that duplicate rule codes are ignored (INSERT OR IGNORE)."""
    insert_rules(db_conn, [sample_rule])
    insert_rules(db_conn, [sample_rule])
    cursor = db_conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM rules")
    assert cursor.fetchone()[0] == 1


def test_get_rejection_by_id(db_conn, sample_rejection):
    """Test fetching a rejection record by ID."""
    insert_rejections(db_conn, [sample_rejection])
    record = get_rejection_by_id(db_conn, 1)
    assert record is not None
    assert record["rejection_code"] == "E001"
    assert record["dept"] == "心内科"


def test_get_rejection_by_id_not_found(db_conn):
    """Test fetching a non-existent rejection returns None."""
    result = get_rejection_by_id(db_conn, 9999)
    assert result is None


def test_get_all_rejections(db_conn, sample_rejection):
    """Test fetching all rejection records."""
    records = [sample_rejection.copy() for _ in range(3)]
    for i, rec in enumerate(records):
        rec["item_code"] = f"D{i:03d}"
    insert_rejections(db_conn, records)

    all_recs = get_all_rejections(db_conn)
    assert len(all_recs) == 3


def test_save_and_get_appeal_record(db_conn, sample_rejection):
    """Test saving and retrieving an appeal record."""
    insert_rejections(db_conn, [sample_rejection])
    appeal_text = "该药品用于急性心肌梗死急诊救治，符合医保报销条件。"
    save_appeal_record(db_conn, 1, appeal_text)

    appeal = get_appeal_by_rejection_id(db_conn, 1)
    assert appeal is not None
    assert appeal["rejection_id"] == 1
    assert appeal["appeal_text"] == appeal_text
    assert appeal["generated_at"] != ""


def test_delete_all_rejections(db_conn, sample_rejection):
    """Test deleting all rejection records."""
    insert_rejections(db_conn, [sample_rejection])
    delete_all_rejections(db_conn)
    assert len(get_all_rejections(db_conn)) == 0


def test_delete_all_rules(db_conn, sample_rule):
    """Test deleting all rules."""
    insert_rules(db_conn, [sample_rule])
    delete_all_rules(db_conn)
    cursor = db_conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM rules")
    assert cursor.fetchone()[0] == 0
