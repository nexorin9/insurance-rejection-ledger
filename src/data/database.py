"""SQLite database initialization and CRUD operations for insurance rejection ledger."""
import sqlite3
from typing import List, Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class RejectionRecord:
    """Standardized rejection record."""
    id: Optional[int] = None
    date: str = ""
    dept: str = ""
    doctor: str = ""
    item_code: str = ""
    item_name: str = ""
    quantity: int = 0
    price: float = 0.0
    amount: float = 0.0
    rejection_code: str = ""
    rejection_reason: str = ""
    deduction_amount: float = 0.0
    mapped_item_name: str = ""
    mapped_institution: str = ""


@dataclass
class Rule:
    """Insurance rule."""
    id: Optional[int] = None
    code: str = ""
    type: str = ""
    condition: str = ""
    action: str = ""
    rule_text: str = ""
    source: str = ""


@dataclass
class AppealRecord:
    """Appeal record."""
    id: Optional[int] = None
    rejection_id: int = 0
    appeal_text: str = ""
    generated_at: str = ""


def init_db(db_path: str) -> sqlite3.Connection:
    """Initialize SQLite database, create tables if not exist.

    Tables:
        rejections: id/date/dept/doctor/item_code/item_name/quantity/price/amount/
                    rejection_code/rejection_reason/deduction_amount/mapped_item_name/mapped_institution
        rules: id/code/type/condition/action/rule_text/source
        appeal_records: id/rejection_id/appeal_text/generated_at
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS rejections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT,
            dept TEXT,
            doctor TEXT,
            item_code TEXT,
            item_name TEXT,
            quantity INTEGER,
            price REAL,
            amount REAL,
            rejection_code TEXT,
            rejection_reason TEXT,
            deduction_amount REAL,
            mapped_item_name TEXT DEFAULT '',
            mapped_institution TEXT DEFAULT ''
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE,
            type TEXT,
            condition TEXT,
            action TEXT,
            rule_text TEXT,
            source TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS appeal_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rejection_id INTEGER,
            appeal_text TEXT,
            generated_at TEXT,
            FOREIGN KEY (rejection_id) REFERENCES rejections(id)
        )
    """)

    conn.commit()
    return conn


def insert_rejections(conn: sqlite3.Connection, records: List[Dict[str, Any]]) -> int:
    """Insert rejection records. Returns count of inserted rows."""
    cursor = conn.cursor()
    inserted = 0
    for record in records:
        cursor.execute("""
            INSERT INTO rejections
            (date, dept, doctor, item_code, item_name, quantity, price, amount,
             rejection_code, rejection_reason, deduction_amount, mapped_item_name, mapped_institution)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            record.get("date", ""),
            record.get("dept", ""),
            record.get("doctor", ""),
            record.get("item_code", ""),
            record.get("item_name", ""),
            record.get("quantity", 0),
            record.get("price", 0.0),
            record.get("amount", 0.0),
            record.get("rejection_code", ""),
            record.get("rejection_reason", ""),
            record.get("deduction_amount", 0.0),
            record.get("mapped_item_name", ""),
            record.get("mapped_institution", ""),
        ))
        inserted += 1
    conn.commit()
    return inserted


def insert_rules(conn: sqlite3.Connection, rules: List[Dict[str, Any]]) -> int:
    """Insert insurance rules. Returns count of inserted rows."""
    cursor = conn.cursor()
    inserted = 0
    for rule in rules:
        cursor.execute("""
            INSERT OR IGNORE INTO rules (code, type, condition, action, rule_text, source)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            rule.get("code", ""),
            rule.get("type", ""),
            rule.get("condition", ""),
            rule.get("action", ""),
            rule.get("rule_text", ""),
            rule.get("source", ""),
        ))
        inserted += cursor.rowcount
    conn.commit()
    return inserted


def get_rejection_by_id(conn: sqlite3.Connection, rejection_id: int) -> Optional[Dict[str, Any]]:
    """Get a single rejection record by ID."""
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM rejections WHERE id = ?", (rejection_id,))
    row = cursor.fetchone()
    if row is None:
        return None
    columns = [desc[0] for desc in cursor.description]
    return dict(zip(columns, row))


def get_all_rejections(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Get all rejection records."""
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM rejections")
    rows = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]
    return [dict(zip(columns, row)) for row in rows]


def save_appeal_record(conn: sqlite3.Connection, rejection_id: int, appeal_text: str) -> None:
    """Save an appeal draft for a rejection."""
    from datetime import datetime
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO appeal_records (rejection_id, appeal_text, generated_at)
        VALUES (?, ?, ?)
    """, (rejection_id, appeal_text, datetime.now().isoformat()))
    conn.commit()


def get_appeal_by_rejection_id(conn: sqlite3.Connection, rejection_id: int) -> Optional[Dict[str, Any]]:
    """Get appeal record by rejection ID."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM appeal_records WHERE rejection_id = ?",
        (rejection_id,)
    )
    row = cursor.fetchone()
    if row is None:
        return None
    columns = [desc[0] for desc in cursor.description]
    return dict(zip(columns, row))


def delete_all_rejections(conn: sqlite3.Connection) -> None:
    """Delete all rejection records (for testing)."""
    cursor = conn.cursor()
    cursor.execute("DELETE FROM rejections")
    conn.commit()


def delete_all_rules(conn: sqlite3.Connection) -> None:
    """Delete all rules (for testing)."""
    cursor = conn.cursor()
    cursor.execute("DELETE FROM rules")
    conn.commit()
