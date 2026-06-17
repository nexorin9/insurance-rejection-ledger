"""matcher 单元测试."""
import pytest

from src.engine.matcher import (
    evaluate_condition,
    evaluate_conditions,
    extract_matched_fields,
    match_record,
    match_reason_selector,
)
from src.engine.rule_parser import Rule, RuleAction, RuleCondition


def make_condition(field: str, operator: str, value: Any) -> RuleCondition:
    return RuleCondition(field=field, operator=operator, value=value)


def make_rule(conditions: list, action: RuleAction = None) -> Rule:
    return Rule(
        id="r1",
        code="R001",
        type="test",
        conditions=conditions,
        action=action or RuleAction(action_type="reject", rejection_code="TEST", message="测试"),
        rule_text="测试规则",
        source="test",
    )


class TestEvaluateCondition:
    def test_numeric_gt(self):
        c = make_condition("amount", ">", 100)
        assert evaluate_condition(c, {"amount": 150}) is True
        assert evaluate_condition(c, {"amount": 50}) is False

    def test_numeric_lt(self):
        c = make_condition("quantity", "<", 10)
        assert evaluate_condition(c, {"quantity": 5}) is True
        assert evaluate_condition(c, {"quantity": 15}) is False

    def test_eq(self):
        c = make_condition("dept", "==", "内科")
        assert evaluate_condition(c, {"dept": "内科"}) is True
        assert evaluate_condition(c, {"dept": "外科"}) is False

    def test_ne(self):
        c = make_condition("dept", "!=", "内科")
        assert evaluate_condition(c, {"dept": "外科"}) is True

    def test_ge(self):
        c = make_condition("amount", ">=", 100)
        assert evaluate_condition(c, {"amount": 100}) is True
        assert evaluate_condition(c, {"amount": 99}) is False

    def test_le(self):
        c = make_condition("amount", "<=", 100)
        assert evaluate_condition(c, {"amount": 100}) is True
        assert evaluate_condition(c, {"amount": 101}) is False

    def test_contains(self):
        c = make_condition("rejection_reason", "contains", "超量")
        assert evaluate_condition(c, {"rejection_reason": "超出用量超量使用"}) is True
        assert evaluate_condition(c, {"rejection_reason": "限医院级别"}) is False

    def test_not_contains(self):
        c = make_condition("rejection_reason", "not_contains", "超量")
        assert evaluate_condition(c, {"rejection_reason": "限医院级别"}) is True

    def test_in(self):
        c = make_condition("dept", "in", ["内科", "外科", "儿科"])
        assert evaluate_condition(c, {"dept": "内科"}) is True
        assert evaluate_condition(c, {"dept": "骨科"}) is False

    def test_not_in(self):
        c = make_condition("dept", "not_in", ["内科", "外科"])
        assert evaluate_condition(c, {"dept": "骨科"}) is True

    def test_missing_field(self):
        c = make_condition("amount", ">", 100)
        assert evaluate_condition(c, {}) is False

    def test_none_value(self):
        c = make_condition("amount", ">", 100)
        assert evaluate_condition(c, {"amount": None}) is False

    def test_unknown_operator(self):
        c = make_condition("amount", "unknown", 100)
        assert evaluate_condition(c, {"amount": 150}) is False

    def test_type_error(self):
        c = make_condition("amount", ">", 100)
        assert evaluate_condition(c, {"amount": "not a number"}) is False


class TestEvaluateConditions:
    def test_and_all_match(self):
        cs = [make_condition("amount", ">", 100), make_condition("quantity", ">", 5)]
        assert evaluate_conditions(cs, {"amount": 150, "quantity": 10}) is True

    def test_and_partial(self):
        cs = [make_condition("amount", ">", 100), make_condition("quantity", ">", 5)]
        assert evaluate_conditions(cs, {"amount": 150, "quantity": 3}) is False

    def test_or_match(self):
        cs = [make_condition("amount", ">", 1000), make_condition("quantity", ">", 5)]
        assert evaluate_conditions(cs, {"amount": 50, "quantity": 10}, logic="OR") is True

    def test_or_none_match(self):
        cs = [make_condition("amount", ">", 1000), make_condition("quantity", ">", 5)]
        assert evaluate_conditions(cs, {"amount": 50, "quantity": 3}, logic="OR") is False

    def test_empty_conditions(self):
        assert evaluate_conditions([], {"amount": 150}) is True


class TestMatchRecord:
    def test_single_rule_match(self):
        r = make_rule([make_condition("amount", ">", 100)])
        record = {"amount": 200}
        results = match_record(record, [r])
        assert len(results) == 1
        assert results[0][0] == r
        assert results[0][1] is True

    def test_single_rule_no_match(self):
        r = make_rule([make_condition("amount", ">", 100)])
        record = {"amount": 50}
        results = match_record(record, [r])
        assert results[0][1] is False

    def test_multiple_rules(self):
        r1 = make_rule([make_condition("amount", ">", 100)])
        r2 = make_rule([make_condition("amount", "<", 50)])
        record = {"amount": 200}
        results = match_record(record, [r1, r2])
        assert results[0][1] is True
        assert results[1][1] is False


class TestMatchReasonSelector:
    def test_empty_matches(self):
        assert match_reason_selector([]) == ""

    def test_select_rejection_code(self):
        action = RuleAction(action_type="reject", rejection_code="E001", message="限医院级别")
        r = make_rule([], action)
        matches = [(r, True)]
        assert match_reason_selector(matches) == "E001"

    def test_fallback_to_message(self):
        action = RuleAction(action_type="reject", rejection_code="", message="超量使用")
        r = make_rule([], action)
        matches = [(r, True)]
        assert match_reason_selector(matches) == "超量使用"

    def test_fallback_to_rule_text(self):
        r = make_rule([])
        r.action = None
        r.rule_text = "默认规则文本"
        matches = [(r, True)]
        assert match_reason_selector(matches) == "默认规则文本"

    def test_no_matched(self):
        action = RuleAction(action_type="reject", rejection_code="E001", message="限医院级别")
        r = make_rule([], action)
        matches = [(r, False)]
        assert match_reason_selector(matches) == ""


class TestExtractMatchedFields:
    def test_extract(self):
        c1 = make_condition("amount", ">", 100)
        c2 = make_condition("dept", "==", "内科")
        r = make_rule([c1, c2])
        record = {"amount": 200, "dept": "内科"}
        matched = extract_matched_fields(record, r)
        assert "amount" in matched
        assert "dept" in matched
        assert matched["amount"]["value"] == 200

    def test_no_matched_condition(self):
        c = make_condition("amount", ">", 1000)
        r = make_rule([c])
        record = {"amount": 50}
        matched = extract_matched_fields(record, r)
        assert matched == {}
