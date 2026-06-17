"""JSON 台账导出器：将拒付记录 + 匹配结果 + 分类 + 申诉建议导出为 ledger.json。"""
import json
import sqlite3
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.data.database import get_all_rejections, get_rejection_by_id, get_appeal_by_rejection_id
from src.classifier.rejection_classifier import classify_rejection
from src.engine.match_recorder import get_match_summary


@dataclass
class LedgerEntry:
    """单条台账条目：拒付记录 + 匹配结果 + 分类 + 申诉建议。"""
    id: int
    date: str
    dept: str
    doctor: str
    item_name: str
    quantity: int
    amount: float
    rejection_code: str
    rejection_reason: str
    deduction_amount: float
    classification: str
    appeal_text: str
    matched_rule_text: str


def _build_ledger_entry(conn: sqlite3.Connection, rejection: Dict[str, Any]) -> LedgerEntry:
    """为单条拒付记录构建完整台账条目。"""
    rejection_id = rejection["id"]

    # 分类
    classification = classify_rejection(
        rejection.get("rejection_code", ""),
        rejection.get("rejection_reason", ""),
    )

    # 申诉建议
    appeal_record = get_appeal_by_rejection_id(conn, rejection_id)
    if appeal_record:
        appeal_text = appeal_record.get("appeal_text", "")
    else:
        appeal_text = ""

    # 命中的规则原文
    match_summary = get_match_summary(conn, rejection_id)
    matched_rules = match_summary.get("matches", [])
    if matched_rules:
        # 取第一条命中的规则原文
        first_match = matched_rules[0]
        rule_id = first_match.get("rule_id", "")
        # 从 rules 表查询 rule_text
        cursor = conn.cursor()
        cursor.execute("SELECT rule_text FROM rules WHERE id = ?", (rule_id,))
        row = cursor.fetchone()
        matched_rule_text = row[0] if row else ""
    else:
        matched_rule_text = ""

    return LedgerEntry(
        id=rejection_id,
        date=rejection.get("date", ""),
        dept=rejection.get("dept", ""),
        doctor=rejection.get("doctor", ""),
        item_name=rejection.get("mapped_item_name") or rejection.get("item_name", ""),
        quantity=rejection.get("quantity", 0),
        amount=rejection.get("amount", 0.0),
        rejection_code=rejection.get("rejection_code", ""),
        rejection_reason=rejection.get("rejection_reason", ""),
        deduction_amount=rejection.get("deduction_amount", 0.0),
        classification=classification,
        appeal_text=appeal_text,
        matched_rule_text=matched_rule_text,
    )


def export_ledger(
    conn: sqlite3.Connection,
    filters: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    从 SQLite 导出完整台账（拒付 + 匹配 + 分类 + 申诉）。

    filters 可选键：date_from, date_to, dept, classification
    """
    all_rejections = get_all_rejections(conn)
    if not all_rejections:
        return []

    all_entries: List[LedgerEntry] = []
    for rejection in all_rejections:
        entry = _build_ledger_entry(conn, rejection)
        all_entries.append(entry)

    # 应用筛选
    filtered = apply_filters(all_entries, filters or {})

    return [_entry_to_dict(e) for e in filtered]


def _entry_to_dict(entry: LedgerEntry) -> Dict[str, Any]:
    """LedgerEntry → plain dict（供 JSON 序列化）。"""
    d = asdict(entry)
    # 追加元字段
    d["_exported_at"] = datetime.now().isoformat()
    return d


def apply_filters(
    records: List[LedgerEntry],
    filters: Dict[str, Any],
) -> List[LedgerEntry]:
    """
    对台账条目列表应用筛选条件。

    filters 键：
        date_from (str): 起始日期（inclusive），格式 YYYY-MM-DD
        date_to   (str): 截止日期（inclusive），格式 YYYY-MM-DD
        dept      (str): 科室名称（精确匹配）
        classification (str): 分类标签（精确匹配）
    """
    result = records

    date_from = filters.get("date_from")
    if date_from:
        result = [r for r in result if r.date >= date_from]

    date_to = filters.get("date_to")
    if date_to:
        result = [r for r in result if r.date <= date_to]

    dept = filters.get("dept")
    if dept:
        result = [r for r in result if r.dept == dept]

    classification = filters.get("classification")
    if classification:
        result = [r for r in result if r.classification == classification]

    return result


def save_ledger_json(ledger: List[Dict[str, Any]], output_path: str) -> None:
    """将台账列表写入 ledger.json 文件（追加 _exported_at 元字段）。"""
    enriched = []
    for entry in ledger:
        e = dict(entry)
        e["_exported_at"] = datetime.now().isoformat()
        enriched.append(e)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(
            enriched,
            f,
            ensure_ascii=False,
            indent=2,
        )


def load_ledger_json(path: str) -> List[Dict[str, Any]]:
    """从 ledger.json 读取台账（用于二次处理）。"""
    with open(path, encoding="utf-8") as f:
        return json.load(f)
