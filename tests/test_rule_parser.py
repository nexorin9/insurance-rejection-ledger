"""规则解析器单元测试。"""
import pytest
from pathlib import Path
from src.engine.rule_parser import (
    RuleCondition,
    RuleAction,
    Rule,
    parse_yaml_rule,
    load_rules,
    validate_rule,
)


class TestRuleCondition:
    def test_valid_operators(self):
        for op in ["starts_with", "==", "!=", ">", "<", ">=", "<=", "contains", "in", "ends_with"]:
            cond = RuleCondition(field="item_code", operator=op, value="E001")
            assert cond.operator == op

    def test_invalid_operator_raises(self):
        with pytest.raises(ValueError, match="Unknown operator"):
            RuleCondition(field="item_code", operator="invalid_op", value="E001")


class TestRuleAction:
    def test_basic_action(self):
        action = RuleAction(action_type="reject", rejection_code="E001", message="限二级以上医院使用")
        assert action.action_type == "reject"
        assert action.rejection_code == "E001"
        assert action.message == "限二级以上医院使用"


class TestParseYamlRule:
    def test_parse_minimal_rule(self):
        rule_dict = {
            "id": "R001",
            "code": "E001",
            "type": "hospital_level",
            "conditions": [
                {"field": "item_code", "operator": "starts_with", "value": "E001"}
            ],
            "action": {
                "action_type": "reject",
                "rejection_code": "E001",
                "message": "限二级以上医院使用"
            },
            "rule_text": "测试条文",
            "source": "测试来源"
        }
        rule = parse_yaml_rule(rule_dict)
        assert rule.id == "R001"
        assert rule.code == "E001"
        assert rule.type == "hospital_level"
        assert len(rule.conditions) == 1
        assert rule.conditions[0].field == "item_code"
        assert rule.conditions[0].operator == "starts_with"
        assert rule.conditions[0].value == "E001"
        assert rule.action.rejection_code == "E001"
        assert rule.rule_text == "测试条文"
        assert rule.source == "测试来源"

    def test_parse_multiple_conditions(self):
        rule_dict = {
            "id": "R003",
            "code": "E003",
            "type": "dosage_limit",
            "conditions": [
                {"field": "item_code", "operator": "starts_with", "value": "E003"},
                {"field": "quantity", "operator": ">", "value": "4"},
            ],
            "action": {
                "action_type": "reject",
                "rejection_code": "E003",
                "message": "超出医保支付限额"
            },
        }
        rule = parse_yaml_rule(rule_dict)
        assert len(rule.conditions) == 2
        assert rule.conditions[0].operator == "starts_with"
        assert rule.conditions[1].operator == ">"

    def test_missing_id_raises(self):
        with pytest.raises(ValueError, match="missing required field"):
            parse_yaml_rule({"code": "E001"})

    def test_missing_conditions_defaults_to_empty(self):
        rule_dict = {
            "id": "R001",
            "code": "E001",
            "type": "hospital_level",
            "action": {
                "action_type": "reject",
                "rejection_code": "E001",
                "message": "test"
            },
        }
        rule = parse_yaml_rule(rule_dict)
        assert rule.conditions == []


class TestLoadRules:
    def test_load_rules_from_file(self, tmp_path):
        rules_yaml = tmp_path / "rules.yaml"
        rules_yaml.write_text(
            "rules:\n"
            "  - id: R001\n"
            "    code: E001\n"
            "    type: hospital_level\n"
            "    conditions:\n"
            "      - field: item_code\n"
            "        operator: starts_with\n"
            "        value: E001\n"
            "    action:\n"
            "      action_type: reject\n"
            "      rejection_code: E001\n"
            "      message: 限二级以上医院使用\n"
            "    rule_text: test text\n"
            "    source: test source\n",
            encoding="utf-8"
        )
        rules = load_rules(rules_yaml)
        assert len(rules) == 1
        assert rules[0].id == "R001"

    def test_file_not_found_raises(self):
        with pytest.raises(FileNotFoundError):
            load_rules("/nonexistent/path/rules.yaml")

    def test_invalid_yaml_structure_raises(self, tmp_path):
        bad_yaml = tmp_path / "bad.yaml"
        bad_yaml.write_text("invalid: [}", encoding="utf-8")
        with pytest.raises(yaml.YAMLError):
            load_rules(bad_yaml)


class TestValidateRule:
    def test_valid_rule(self):
        rule = Rule(
            id="R001",
            code="E001",
            type="hospital_level",
            conditions=[RuleCondition(field="item_code", operator="starts_with", value="E001")],
            action=RuleAction(action_type="reject", rejection_code="E001", message="test"),
        )
        assert validate_rule(rule) is True

    def test_missing_id(self):
        rule = Rule(
            id="",
            code="E001",
            type="hospital_level",
            action=RuleAction(action_type="reject", rejection_code="E001", message="test"),
        )
        assert validate_rule(rule) is False

    def test_missing_code(self):
        rule = Rule(
            id="R001",
            code="",
            type="hospital_level",
            action=RuleAction(action_type="reject", rejection_code="E001", message="test"),
        )
        assert validate_rule(rule) is False

    def test_missing_action(self):
        rule = Rule(
            id="R001",
            code="E001",
            type="hospital_level",
            conditions=[],
            action=None,
        )
        assert validate_rule(rule) is False

    def test_condition_invalid_operator(self):
        rule = Rule(
            id="R001",
            code="E001",
            type="hospital_level",
            conditions=[RuleCondition(field="item_code", operator="invalid", value="E001")],
            action=RuleAction(action_type="reject", rejection_code="E001", message="test"),
        )
        assert validate_rule(rule) is False

    def test_condition_empty_field(self):
        rule = Rule(
            id="R001",
            code="E001",
            type="hospital_level",
            conditions=[RuleCondition(field="", operator="starts_with", value="E001")],
            action=RuleAction(action_type="reject", rejection_code="E001", message="test"),
        )
        assert validate_rule(rule) is False
