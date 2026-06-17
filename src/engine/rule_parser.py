"""YAML 规则解析器：将 rules.yaml 转换为内部 Rule 对象。"""
from __future__ import annotations

import yaml
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class RuleCondition:
    """规则条件：field/operator/value 三元组。"""
    field: str
    operator: str  # starts_with | == | != | > | < | >= | <= | contains | in | ends_with
    value: Any

    def __post_init__(self):
        valid_ops = {"starts_with", "==", "!=", ">", "<", ">=", "<=", "contains", "in", "ends_with"}
        if self.operator not in valid_ops:
            raise ValueError(f"Unknown operator: {self.operator}")


@dataclass
class RuleAction:
    """规则动作：action_type/rejection_code/message。"""
    action_type: str
    rejection_code: str
    message: str


@dataclass
class Rule:
    """完整规则对象。"""
    id: str
    code: str
    type: str
    conditions: list[RuleCondition] = field(default_factory=list)
    action: RuleAction | None = None
    rule_text: str = ""
    source: str = ""


def parse_yaml_rule(yaml_dict: dict[str, Any]) -> Rule:
    """将 YAML dict 转换为 Rule 对象。"""
    if "id" not in yaml_dict:
        raise ValueError("Rule dict missing required field: 'id'")

    conditions = []
    for cond in yaml_dict.get("conditions", []):
        conditions.append(RuleCondition(
            field=str(cond.get("field", "")),
            operator=str(cond.get("operator", "")),
            value=cond.get("value", ""),
        ))

    action_dict = yaml_dict.get("action", {})
    action = RuleAction(
        action_type=str(action_dict.get("action_type", "")),
        rejection_code=str(action_dict.get("rejection_code", "")),
        message=str(action_dict.get("message", "")),
    )

    return Rule(
        id=str(yaml_dict["id"]),
        code=str(yaml_dict.get("code", "")),
        type=str(yaml_dict.get("type", "")),
        conditions=conditions,
        action=action,
        rule_text=str(yaml_dict.get("rule_text", "")),
        source=str(yaml_dict.get("source", "")),
    )


def load_rules(yaml_path: str | Path) -> list[Rule]:
    """加载并解析完整规则集。"""
    path = Path(yaml_path)
    if not path.exists():
        raise FileNotFoundError(f"Rules file not found: {path}")

    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    if not raw or "rules" not in raw:
        raise ValueError("Invalid rules YAML: missing top-level 'rules' key")

    rules = []
    for rule_dict in raw["rules"]:
        rules.append(parse_yaml_rule(rule_dict))

    return rules


def validate_rule(rule: Rule) -> bool:
    """检查规则结构完整性。返回 True 表示结构合法。"""
    if not rule.id:
        return False
    if not rule.code:
        return False
    if not rule.action:
        return False
    if not rule.action.rejection_code:
        return False
    for cond in rule.conditions:
        if not cond.field:
            return False
        if cond.operator not in {"starts_with", "==", "!=", ">", "<", ">=", "<=", "contains", "in", "ends_with"}:
            return False
    return True
