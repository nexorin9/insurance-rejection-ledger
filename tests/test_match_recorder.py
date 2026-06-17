"""match_recorder 单元测试：批量匹配、归因汇总场景。"""
import json
import sqlite3
import pytest
from typing import Any

from src.engine.match_recorder import (
    MatchResult,
    _ensure_match_results_table,
    record_match_result,
    get_match_summary,
    batch_match_and_record,
    generate_attribution_report,
)
from src.engine.rule_parser import Rule, RuleAction, RuleCondition


def _make_rule(rule_id: str, code: str, field: str, operator: str, value: Any) -> Rule:
    return Rule(
        id=rule_id,
        code=code,
        type="test",
        conditions=[RuleCondition(field=field, operator=operator, value=value)],
        action=RuleAction(action_type="reject", rejection_code=code, message=f"规则{code}"),
        rule_text=f"规则{code}正文",
        source="test",
    )


class TestEnsureMatchResultsTable:
    def test_creates_table_if_not_exists(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = sqlite3.connect(db_path)
        _ensure_match_results_table(conn)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='match_results'"
        )
        row = cursor.fetchone()
        assert row is not None
        conn.close()


class TestRecordMatchResult:
    def test_insert_single_result(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = sqlite3.connect(db_path)
        _ensure_match_results_table(conn)

        result = MatchResult(
            rejection_id=1,
            rule_id="r1",
            rule_code="E001",
            rejection_reason="限医院级别",
            matched_fields={"dept": {"value": "内科", "operator": "==", "condition_value": "内科"}},
            deduction_amount=150.5,
        )
        record_match_result(conn, result)

        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM match_results")
        assert cursor.fetchone()[0] == 1

        cursor.execute("SELECT rejection_id, rule_code, deduction_amount FROM match_results")
        row = cursor.fetchone()
        assert row == (1, "E001", 150.5)
        conn.close()

    def test_multiple_results_same_rejection(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = sqlite3.connect(db_path)
        _ensure_match_results_table(conn)

        for i in range(3):
            result = MatchResult(
                rejection_id=1,
                rule_id=f"r{i}",
                rule_code=f"E00{i}",
                rejection_reason=f"原因{i}",
                matched_fields={},
                deduction_amount=10.0 * (i + 1),
            )
            record_match_result(conn, result)

        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM match_results")
        assert cursor.fetchone()[0] == 3
        conn.close()


class TestGetMatchSummary:
    def test_no_matches(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = sqlite3.connect(db_path)
        _ensure_match_results_table(conn)

        summary = get_match_summary(conn, 999)
        assert summary["rejection_id"] == 999
        assert summary["matches"] == []
        assert summary["total_deduction"] == 0.0
        conn.close()

    def test_with_matches(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = sqlite3.connect(db_path)
        _ensure_match_results_table(conn)

        for i in range(2):
            result = MatchResult(
                rejection_id=5,
                rule_id=f"r{i}",
                rule_code=f"E00{i}",
                rejection_reason="限医院级别",
                matched_fields={"dept": {"value": "内科"}},
                deduction_amount=100.0 + i * 50,
            )
            record_match_result(conn, result)

        summary = get_match_summary(conn, 5)
        assert summary["rejection_id"] == 5
        assert len(summary["matches"]) == 2
        assert summary["total_deduction"] == 250.0
        conn.close()


class TestBatchMatchAndRecord:
    def test_batch_match_and_record(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = sqlite3.connect(db_path)
        _ensure_match_results_table(conn)

        # 准备测试记录
        records = [
            {"id": 1, "dept": "内科", "amount": 200.0, "deduction_amount": 100.0},
            {"id": 2, "dept": "外科", "amount": 50.0, "deduction_amount": 0.0},
            {"id": 3, "dept": "内科", "amount": 300.0, "deduction_amount": 200.0},
        ]

        # 准备规则：dept == "内科" 命中
        rules = [_make_rule("r1", "E001", "dept", "==", "内科")]

        results = batch_match_and_record(records, rules, conn)

        # 记录1和记录3应命中（dept=内科）
        matched_ids = {r.rejection_id for r in results}
        assert matched_ids == {1, 3}

        # 验证数据库中的记录数
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM match_results")
        assert cursor.fetchone()[0] == 2

        conn.close()

    def test_no_rules_match(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = sqlite3.connect(db_path)
        _ensure_match_results_table(conn)

        records = [{"id": 1, "dept": "外科", "deduction_amount": 50.0}]
        rules = [_make_rule("r1", "E001", "dept", "==", "内科")]

        results = batch_match_and_record(records, rules, conn)
        assert results == []

        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM match_results")
        assert cursor.fetchone()[0] == 0
        conn.close()


class TestGenerateAttributionReport:
    def test_empty_report(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = sqlite3.connect(db_path)
        _ensure_match_results_table(conn)

        report = generate_attribution_report(conn)
        assert report == []
        conn.close()

    def test_attribution_by_type(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = sqlite3.connect(db_path)
        _ensure_match_results_table(conn)

        # 注入两条同一类型的匹配结果
        for rid in (1, 2):
            result = MatchResult(
                rejection_id=rid,
                rule_id="r1",
                rule_code="E001",
                rejection_reason="限医院级别",
                matched_fields={},
                deduction_amount=100.0,
            )
            record_match_result(conn, result)

        # 另一类型
        result2 = MatchResult(
            rejection_id=3,
            rule_id="r2",
            rule_code="E002",
            rejection_reason="超适应症",
            matched_fields={},
            deduction_amount=200.0,
        )
        record_match_result(conn, result2)

        report = generate_attribution_report(conn)

        # 转换为 dict 便于断言
        report_dict = {r["rejection_reason"]: r for r in report}
        assert "限医院级别" in report_dict
        assert report_dict["限医院级别"]["hit_count"] == 2
        assert report_dict["限医院级别"]["total_deduction"] == 200.0
        assert "超适应症" in report_dict
        assert report_dict["超适应症"]["hit_count"] == 1
        assert report_dict["超适应症"]["total_deduction"] == 200.0
        conn.close()

    def test_report_sorted_by_hit_count(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = sqlite3.connect(db_path)
        _ensure_match_results_table(conn)

        # 高频类型（3次）
        for rid in (1, 2, 3):
            result = MatchResult(
                rejection_id=rid,
                rule_id="r1",
                rule_code="E001",
                rejection_reason="限医院级别",
                matched_fields={},
                deduction_amount=100.0,
            )
            record_match_result(conn, result)

        # 低频类型（1次）
        result2 = MatchResult(
            rejection_id=4,
            rule_id="r2",
            rule_code="E002",
            rejection_reason="超适应症",
            matched_fields={},
            deduction_amount=200.0,
        )
        record_match_result(conn, result2)

        report = generate_attribution_report(conn)
        # 按 hit_count DESC，第一条应为高频类型
        assert report[0]["rejection_reason"] == "限医院级别"
        assert report[0]["hit_count"] == 3
        conn.close()
