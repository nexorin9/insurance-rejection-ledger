"""规则条件匹配引擎."""
from __future__ import annotations

import operator
from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple, Union

from src.engine.rule_parser import Rule, RuleCondition


OP_MAP = {
    ">": operator.gt,
    "<": operator.lt,
    "==": operator.eq,
    "!=": operator.ne,
    ">=": operator.ge,
    "<=": operator.le,
    "contains": lambda a, b: b in str(a),
    "not_contains": lambda a, b: b not in str(a),
    "starts_with": lambda a, b: str(a).startswith(b),
    "ends_with": lambda a, b: str(a).endswith(b),
    "in": lambda a, b: a in b if isinstance(b, (list, tuple, set)) else a == b,
    "not_in": lambda a, b: a not in b if isinstance(b, (list, tuple, set)) else a != b,
}


def evaluate_condition(condition: RuleCondition, record: Dict[str, Any]) -> bool:
    """执行单条条件判断."""
    field_value = record.get(condition.field)

    if field_value is None:
        return False

    op_func = OP_MAP.get(condition.operator)
    if op_func is None:
        return False

    # 类型强制转换：若 field_value 为数值但 condition.value 为字符串，尝试转换
    cond_value = condition.value
    if isinstance(field_value, (int, float)) and isinstance(cond_value, str):
        try:
            cond_value = float(cond_value) if "." in cond_value else int(cond_value)
        except (ValueError, TypeError):
            pass  # 保持原值，op_func 可能仍会抛出 TypeError

    try:
        return op_func(field_value, cond_value)
    except (TypeError, ValueError):
        return False


def evaluate_conditions(
    conditions: List[RuleCondition], record: Dict[str, Any], logic: str = "AND"
) -> bool:
    """多条件组合判断（AND/OR）."""
    if not conditions:
        return True

    if logic == "OR":
        return any(evaluate_condition(c, record) for c in conditions)
    return all(evaluate_condition(c, record) for c in conditions)


def match_record(
    record: Dict[str, Any], rules: List[Rule]
) -> List[Tuple[Rule, bool]]:
    """返回匹配结果列表."""
    results: List[Tuple[Rule, bool]] = []
    for rule in rules:
        matched = evaluate_conditions(rule.conditions, record, logic="AND")
        results.append((rule, matched))
    return results


def match_reason_selector(matches: List[Tuple[Rule, bool]]) -> str:
    """从匹配的规则中选择最优拒绝原因（优先精确匹配 > 模糊匹配）."""
    matched_rules = [rule for rule, matched in matches if matched]
    if not matched_rules:
        return ""

    # 优先选择有明确 rejection_code 的规则
    for rule in matched_rules:
        if rule.action and rule.action.rejection_code:
            return rule.action.rejection_code

    # 其次选择 action.message
    for rule in matched_rules:
        if rule.action and rule.action.message:
            return rule.action.message

    return matched_rules[0].rule_text if matched_rules else ""


def extract_matched_fields(record: Dict[str, Any], rule: Rule) -> Dict[str, Any]:
    """提取被命中的字段及值."""
    matched: Dict[str, Any] = {}
    for cond in rule.conditions:
        if evaluate_condition(cond, record):
            matched[cond.field] = {
                "value": record.get(cond.field),
                "operator": cond.operator,
                "condition_value": cond.value,
            }
    return matched
