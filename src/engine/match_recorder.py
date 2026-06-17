"""费用明细匹配与命中记录：匹配结果写入 SQLite，归因汇总。"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional

from src.engine.matcher import match_record, match_reason_selector, extract_matched_fields
from src.engine.rule_parser import Rule


@dataclass
class MatchResult:
    """单条拒付的匹配结果。"""
    rejection_id: int
    rule_id: str
    rule_code: str
    rejection_reason: str
    matched_fields: Dict[str, Any]
    deduction_amount: float


def _ensure_match_results_table(conn: sqlite3.Connection) -> None:
    """确保 match_results 表存在。"""
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS match_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rejection_id INTEGER NOT NULL,
            rule_id TEXT NOT NULL,
            rule_code TEXT,
            rejection_reason TEXT,
            matched_fields TEXT,
            deduction_amount REAL,
            FOREIGN KEY (rejection_id) REFERENCES rejections(id)
        )
    """)
    conn.commit()


def record_match_result(conn: sqlite3.Connection, result: MatchResult) -> None:
    """写入单条匹配结果到 SQLite。"""
    _ensure_match_results_table(conn)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO match_results
        (rejection_id, rule_id, rule_code, rejection_reason, matched_fields, deduction_amount)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        result.rejection_id,
        result.rule_id,
        result.rule_code,
        result.rejection_reason,
        json.dumps(result.matched_fields, ensure_ascii=False),
        result.deduction_amount,
    ))
    conn.commit()


def get_match_summary(conn: sqlite3.Connection, rejection_id: int) -> Dict[str, Any]:
    """获取某笔拒付的完整匹配摘要。"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT rule_id, rule_code, rejection_reason, matched_fields, deduction_amount
        FROM match_results WHERE rejection_id = ?
    """, (rejection_id,))
    rows = cursor.fetchall()
    if not rows:
        return {"rejection_id": rejection_id, "matches": [], "total_deduction": 0.0}

    matches = []
    total_deduction = 0.0
    for row in rows:
        matched_fields = json.loads(row[3]) if row[3] else {}
        deduction = row[4] if row[4] is not None else 0.0
        matches.append({
            "rule_id": row[0],
            "rule_code": row[1],
            "rejection_reason": row[2],
            "matched_fields": matched_fields,
            "deduction_amount": deduction,
        })
        total_deduction += deduction

    return {
        "rejection_id": rejection_id,
        "matches": matches,
        "total_deduction": total_deduction,
    }


def batch_match_and_record(
    records: List[Dict[str, Any]],
    rules: List[Rule],
    conn: sqlite3.Connection,
) -> List[MatchResult]:
    """
    对拒付记录批量执行规则匹配，并将结果写入 match_results 表。
    返回匹配结果列表（仅保留命中的规则）。
    """
    _ensure_match_results_table(conn)
    results: List[MatchResult] = []

    for record in records:
        rejection_id = record.get("id")
        if rejection_id is None:
            continue

        # 执行规则匹配
        match_results = match_record(record, rules)
        matched_rules = [rule for rule, matched in match_results if matched]

        for rule in matched_rules:
            matched_fields = extract_matched_fields(record, rule)
            reason = match_reason_selector(match_results)

            result = MatchResult(
                rejection_id=rejection_id,
                rule_id=rule.id,
                rule_code=rule.code,
                rejection_reason=reason,
                matched_fields=matched_fields,
                deduction_amount=float(record.get("deduction_amount", 0.0)),
            )
            record_match_result(conn, result)
            results.append(result)

    return results


def generate_attribution_report(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """
    生成归因汇总：按拒付类型（rejection_reason_prefix）统计命中次数与扣款总额。
    """
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            mr.rejection_reason,
            mr.rule_code,
            COUNT(*) as hit_count,
            SUM(mr.deduction_amount) as total_deduction
        FROM match_results mr
        GROUP BY mr.rejection_reason, mr.rule_code
        ORDER BY hit_count DESC
    """)
    rows = cursor.fetchall()

    report: List[Dict[str, Any]] = []
    for row in rows:
        report.append({
            "rejection_reason": row[0] or "未知",
            "rule_code": row[1] or "",
            "hit_count": row[2],
            "total_deduction": row[3] if row[3] is not None else 0.0,
        })

    return report
