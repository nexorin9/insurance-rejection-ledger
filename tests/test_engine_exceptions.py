"""规则引擎异常处理单元测试。"""

import pytest
import time
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dataclasses import dataclass, field
from typing import Optional, List

from src.engine.exceptions import (
    RuleParseError,
    RuleMatchError,
    DataValidationError,
    RuleEngineTimeoutError,
    with_timeout,
    validate_no_circular_ref,
    TimeoutException,
)


# 简单规则对象用于测试
@dataclass
class SimpleCondition:
    referenced_rule_id: Optional[str] = None


@dataclass
class SimpleRule:
    id: str
    conditions: List[SimpleCondition] = field(default_factory=list)


class TestRuleExceptions:
    """测试各类异常类型。"""

    def test_rule_parse_error(self):
        err = RuleParseError("规则格式错误")
        assert str(err) == "规则格式错误"
        assert isinstance(err, Exception)

    def test_rule_match_error(self):
        err = RuleMatchError("匹配失败")
        assert str(err) == "匹配失败"

    def test_data_validation_error(self):
        err = DataValidationError("数据校验失败")
        assert str(err) == "数据校验失败"

    def test_timeout_error(self):
        err = RuleEngineTimeoutError("执行超时")
        assert "超时" in str(err)


class TestWithTimeout:
    """测试 with_timeout 装饰器。"""

    def test_function_completes_within_time(self):
        """正常完成的函数应在时限内返回。"""

        @with_timeout(max_seconds=5)
        def quick_func():
            return 42

        result = quick_func()
        assert result == 42

    def test_function_raises_timeout(self):
        """执行超长函数应抛出 RuleEngineTimeoutError。"""

        @with_timeout(max_seconds=1)
        def long_func():
            time.sleep(3)

        with pytest.raises(RuleEngineTimeoutError):
            long_func()


class TestCircularRefValidation:
    """测试循环引用检测。"""

    def test_empty_rules(self):
        """空规则列表不应抛出异常。"""
        validate_no_circular_ref([])

    def test_single_rule_no_circular(self):
        """单个规则无循环引用。"""
        rule = SimpleRule(id="rule1")
        # 不应抛出
        validate_no_circular_ref([rule])

    def test_multiple_rules_no_circular(self):
        """多个无关联规则不应抛出。"""
        rules = [
            SimpleRule(id="rule1"),
            SimpleRule(id="rule2"),
            SimpleRule(id="rule3"),
        ]
        validate_no_circular_ref(rules)

    def test_self_reference_detected(self):
        """规则引用自身应被检测。"""
        rule = SimpleRule(
            id="rule1",
            conditions=[SimpleCondition(referenced_rule_id="rule1")]
        )
        with pytest.raises(RuleParseError) as exc_info:
            validate_no_circular_ref([rule])
        assert "循环引用" in str(exc_info.value) or "疑似循环" in str(exc_info.value)

    def test_deep_nesting_detected(self):
        """深度过大的嵌套应被检测。"""
        # 构造超过100层深度的规则链
        rules = []
        for i in range(105):
            ref_id = f"rule{i - 1}" if i > 0 else None
            rules.append(
                SimpleRule(
                    id=f"rule{i}",
                    conditions=[SimpleCondition(referenced_rule_id=ref_id)]
                    if ref_id else []
                )
            )
        with pytest.raises(RuleParseError) as exc_info:
            validate_no_circular_ref(rules)
        assert "深度过大" in str(exc_info.value) or "疑似循环" in str(exc_info.value)
