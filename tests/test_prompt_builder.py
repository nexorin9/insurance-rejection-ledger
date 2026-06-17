"""单元测试：LLM prompt 构造器。"""
import pytest
from datetime import date
from decimal import Decimal

from src.data.parser import RejectionRecord
from src.engine.rule_parser import Rule, RuleCondition, RuleAction
from src.llm.prompt_builder import (
    AppealPromptConfig,
    build_appeal_prompt,
    build_rule_constraint_section,
    build_fee_detail_section,
    build_history_section,
    get_prompt_token_count,
)


def make_record(
    rejection_code: str = "E001",
    rejection_reason: str = "限二级以上医院使用",
) -> RejectionRecord:
    """创建测试用 RejectionRecord。"""
    return RejectionRecord(
        date=date(2025, 1, 15),
        dept="心内科",
        doctor="张三",
        item_code="J01GB6",
        item_name="头孢克肟",
        quantity=10,
        price=Decimal("8.50"),
        amount=Decimal("85.00"),
        rejection_code=rejection_code,
        rejection_reason=rejection_reason,
        deduction_amount=Decimal("85.00"),
    )


def make_rule(
    code: str = "R001",
    rule_text: str = "仅限二级以上医院使用",
    source: str = "医保目录 V3.2",
) -> Rule:
    """创建测试用 Rule。"""
    return Rule(
        id="1",
        code=code,
        type="限医院级别",
        conditions=[
            RuleCondition(field="item_code", operator="starts_with", value="J01"),
        ],
        action=RuleAction(
            action_type="reject",
            rejection_code="E001",
            message="超出医保支付范围",
        ),
        rule_text=rule_text,
        source=source,
    )


class TestBuildRuleConstraintSection:
    def test_includes_code_and_text(self):
        rule = make_rule(code="R001", rule_text="仅限二级以上医院使用")
        section = build_rule_constraint_section(rule)
        assert "规则编号：R001" in section
        assert "规则原文：仅限二级以上医院使用" in section

    def test_includes_source(self):
        rule = make_rule(source="医保目录 V3.2")
        section = build_rule_constraint_section(rule)
        assert "医保目录 V3.2" in section

    def test_includes_type(self):
        rule = make_rule()
        section = build_rule_constraint_section(rule)
        assert "限医院级别" in section

    def test_empty_rule_shows_placeholder(self):
        rule = Rule(id="1", code="", type="", conditions=[], rule_text="", source="")
        section = build_rule_constraint_section(rule)
        assert "未提供规则详细信息" in section


class TestBuildFeeDetailSection:
    def test_contains_all_fields(self):
        record = make_record()
        section = build_fee_detail_section(record)
        assert "心内科" in section
        assert "张三" in section
        assert "J01GB6" in section
        assert "头孢克肟" in section
        assert "10" in section
        assert "8.50" in section
        assert "85.00" in section
        assert "E001" in section
        assert "限二级以上医院使用" in section

    def test_record_date_formatted(self):
        record = make_record()
        section = build_fee_detail_section(record)
        assert "2025-01-15" in section


class TestBuildHistorySection:
    def test_empty_examples_returns_empty_string(self):
        assert build_history_section(None) == ""
        assert build_history_section([]) == ""

    def test_includes_up_to_three_examples(self):
        examples = [
            {"appeal_text": "第一次申诉文本", "rejection_reason": "E001"},
            {"appeal_text": "第二次申诉文本", "rejection_reason": "E002"},
            {"appeal_text": "第三次申诉文本", "rejection_reason": "E003"},
            {"appeal_text": "第四次申诉文本", "rejection_reason": "E004"},
        ]
        section = build_history_section(examples)
        assert "案例1" in section
        assert "案例2" in section
        assert "案例3" in section
        assert "案例4" not in section

    def test_truncates_long_appeal_text(self):
        long_text = "A" * 300
        examples = [{"appeal_text": long_text, "rejection_reason": "E001", "result_note": "通过"}]
        section = build_history_section(examples)
        assert "..." in section
        # Full 300-char text must not appear verbatim; truncated version (200 + ...) should
        assert ("A" * 300) not in section


class TestBuildAppealPrompt:
    def test_prompt_contains_rule_constraint(self):
        record = make_record()
        rule = make_rule()
        prompt = build_appeal_prompt(record, rule, "限医院级别")
        assert "仅使用以下提供的规则信息生成申诉建议" in prompt

    def test_prompt_contains_classification(self):
        record = make_record()
        rule = make_rule()
        prompt = build_appeal_prompt(record, rule, "限医院级别")
        assert "限医院级别" in prompt

    def test_prompt_contains_fee_details(self):
        record = make_record()
        rule = make_rule()
        prompt = build_appeal_prompt(record, rule, "限医院级别")
        assert "心内科" in prompt
        assert "头孢克肟" in prompt

    def test_prompt_contains_rule_section(self):
        record = make_record()
        rule = make_rule(code="R001", rule_text="仅限二级以上医院使用")
        prompt = build_appeal_prompt(record, rule, "限医院级别")
        assert "R001" in prompt
        assert "仅限二级以上医院使用" in prompt

    def test_prompt_contains_history_when_provided(self):
        record = make_record()
        rule = make_rule()
        examples = [{"appeal_text": "建议申诉", "rejection_reason": "E001", "result_note": "通过"}]
        prompt = build_appeal_prompt(record, rule, "限医院级别", history_examples=examples)
        assert "历史申诉案例" in prompt

    def test_prompt_excludes_history_when_empty(self):
        record = make_record()
        rule = make_rule()
        prompt = build_appeal_prompt(record, rule, "限医院级别", history_examples=None)
        assert "历史申诉案例" not in prompt

    def test_prompt_contains_output_format(self):
        record = make_record()
        rule = make_rule()
        prompt = build_appeal_prompt(record, rule, "限医院级别")
        assert "申诉要点" in prompt
        assert "规则依据" in prompt
        assert "补充说明" in prompt
        assert "建议行动" in prompt


class TestGetPromptTokenCount:
    def test_returns_positive_integer(self):
        count = get_prompt_token_count("hello world")
        assert count > 0

    def test_longer_text_has_more_tokens(self):
        short = "hello"
        long_text = "hello world this is a longer sentence"
        assert get_prompt_token_count(long_text) > get_prompt_token_count(short)

    def test_chinese_text_estimated(self):
        chinese = "这是一段中文文本"
        count = get_prompt_token_count(chinese)
        assert count > 0


class TestAppealPromptConfig:
    def test_default_values(self):
        config = AppealPromptConfig()
        assert config.max_tokens == 1024
        assert config.temperature == 0.3
        assert "仅使用以下提供的规则信息" in config.rule_constraint

    def test_custom_values(self):
        config = AppealPromptConfig(max_tokens=2048, temperature=0.5)
        assert config.max_tokens == 2048
        assert config.temperature == 0.5
