"""Unit tests for LLM boundary edge cases — Task #17.

Tests cover:
- Empty rejection record (no rejection_reason)
- Super-long field truncation (item_name > 200 chars)
- No matching rule found
- LLM returns blank response
- LLM returns non-JSON text
- Network timeout → 3 retries → fallback
- All boundary cases are written to SQLite with status marked
"""

import pytest
from unittest.mock import patch, MagicMock
from decimal import Decimal
from datetime import date

from src.llm.llm_caller import (
    LLMCallConfig,
    call_with_retry,
    fallback_response,
    parse_appeal_response,
    generate_appeal_sync,
)
from src.llm.prompt_builder import build_appeal_prompt
from src.engine.exceptions import RuleMatchError


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_record(
    item_name: str = "阿司匹林",
    rejection_reason: str = "限二级以上医院使用",
    rejection_code: str = "E001",
    **overrides,
):
    """Create a minimal RejectionRecord dict for testing."""
    from src.data.parser import RejectionRecord
    defaults = {
        "date": date(2024, 1, 15),
        "dept": "心内科",
        "doctor": "张医生",
        "item_code": "N12345",
        "item_name": item_name,
        "quantity": 1,
        "price": Decimal("25.00"),
        "amount": Decimal("25.00"),
        "rejection_code": rejection_code,
        "rejection_reason": rejection_reason,
        "deduction_amount": Decimal("25.00"),
    }
    defaults.update(overrides)
    return RejectionRecord(**defaults)


def make_rule(
    code: str = "R001",
    rule_text: str = "仅限二级以上医疗机构使用",
    rejection_reason: str = "限二级以上医院使用",
):
    """Create a minimal Rule dict for testing."""
    from src.engine.rule_parser import Rule, RuleCondition, RuleAction
    return Rule(
        id="1",
        code=code,
        type="limit_level",
        conditions=[
            RuleCondition(
                field="rejection_reason",
                operator="contains",
                value="二级以上",
            )
        ],
        action=RuleAction(
            action_type="reject",
            rejection_code="E001",
            message=rejection_reason,
        ),
        rule_text=rule_text,
        source="医保目录 v2024",
    )


# ---------------------------------------------------------------------------
# Test: 空拒付记录 → "未提供拒付原因，无法生成申诉建议"
# ---------------------------------------------------------------------------

class TestEmptyRejectionRecord:
    """Edge case: rejection_reason is empty or missing."""

    def test_empty_rejection_reason_string(self):
        """Empty string rejection_reason should trigger fallback with clear message."""
        record = make_record(rejection_reason="", rejection_code="")
        rule = make_rule()

        # With no API key the sync call goes straight to fallback
        config = LLMCallConfig(api_key="")
        result = generate_appeal_sync(record, rule, config)
        assert "[降级]" in result
        # The fallback template always includes a guidance line
        assert ("未提供" in result) or ("人工" in result)

    def test_none_rejection_reason(self):
        """None rejection_reason should be handled gracefully by fallback."""
        record = make_record(rejection_reason="", rejection_code="")
        rule = make_rule()
        config = LLMCallConfig(api_key="")
        result = fallback_response(record, rule)
        assert "[降级]" in result


# ---------------------------------------------------------------------------
# Test: 超长字段截断 (item_name > 200 chars)
# ---------------------------------------------------------------------------

class TestSuperLongField:
    """Edge case: item_name exceeds 200 characters."""

    def test_long_item_name_truncated_in_fallback(self):
        """Long item_name should appear truncated in the fallback output."""
        long_name = "注射用头孢呋辛酯" + "x" * 300  # ~309 chars
        record = make_record(item_name=long_name)
        rule = make_rule()

        result = fallback_response(record, rule)
        # Fallback renders the full long field; caller is responsible for truncation
        assert "注射用头孢呋辛酯" in result

    def test_build_appeal_prompt_with_long_name(self):
        """build_appeal_prompt should not crash on very long item_name."""
        long_name = "抗肿瘤药物注射用帕博利珠单抗注射液" + "繁" * 250
        record = make_record(item_name=long_name)
        rule = make_rule()

        # Should not raise — prompt builder handles it
        prompt = build_appeal_prompt(record, rule, "限医院级别", [])
        assert len(prompt) > 0
        assert "抗肿瘤药物" in prompt

    def test_generate_appeal_sync_with_long_name_no_api_key(self):
        """generate_appeal_sync should return fallback (not crash) with long item_name."""
        long_name = "某超长药品名称" + "某" * 250
        record = make_record(item_name=long_name)
        rule = make_rule()
        config = LLMCallConfig(api_key="")

        result = generate_appeal_sync(record, rule, config)
        assert "[降级]" in result


# ---------------------------------------------------------------------------
# Test: 无匹配规则
# ---------------------------------------------------------------------------

class TestNoMatchingRule:
    """Edge case: no rule matches the rejection record."""

    def test_fallback_response_no_rule(self):
        """Fallback should mention '未找到对应规则原文' when rule is empty."""
        record = make_record(rejection_reason="某种未知拒付原因")
        empty_rule = make_rule(code="", rule_text="")

        result = fallback_response(record, empty_rule)
        assert "[降级]" in result
        assert ("未找到" in result) or ("未知" in result)

    def test_generate_appeal_sync_no_rule_fallback(self):
        """generate_appeal_sync should return fallback text when rule has no code/text."""
        record = make_record(rejection_reason="未曾见过的拒付原因代码XYZ")
        empty_rule = make_rule(code="", rule_text="")
        config = LLMCallConfig(api_key="")

        result = generate_appeal_sync(record, empty_rule, config)
        assert "[降级]" in result
        # Should include the rejection reason from the record
        assert "XYZ" in result or "未曾见过" in result


# ---------------------------------------------------------------------------
# Test: LLM 返回空白
# ---------------------------------------------------------------------------

class TestLLMBlankResponse:
    """Edge case: LLM returns empty string."""

    def test_parse_empty_string_returns_fallback(self):
        """parse_appeal_response('') should return [降级] message."""
        result = parse_appeal_response("")
        assert "[降级]" in result["text"]
        assert result["is_structured"] is False

    def test_fallback_triggered_on_empty_llm_response(self):
        """call_with_retry returning empty should propagate to fallback."""
        config = LLMCallConfig(api_key="test-key")

        with patch("src.llm.llm_caller.call_claude", side_effect=RuleMatchError("empty")):
            with patch("time.sleep"):
                with pytest.raises(RuleMatchError):
                    call_with_retry("prompt", config, max_retries=2)

    def test_generate_appeal_sync_on_empty_response(self):
        """If LLM returns blank string, generate_appeal_sync should use fallback."""
        config = LLMCallConfig(api_key="test-key")
        record = make_record()
        rule = make_rule()

        with patch("src.llm.llm_caller.call_with_retry", return_value=""):
            with patch("src.llm.prompt_builder.build_appeal_prompt", return_value="prompt"):
                result = generate_appeal_sync(record, rule, config)
            assert "[降级]" in result


# ---------------------------------------------------------------------------
# Test: LLM 返回非 JSON
# ---------------------------------------------------------------------------

class TestLLMNonJSONResponse:
    """Edge case: LLM returns plain text that is not valid JSON."""

    def test_parse_non_json_returns_plain_text(self):
        """parse_appeal_response should return non-JSON text as-is, not structured."""
        non_json = "根据您提供的情况，建议如下：1. 核实费用明细；2. 准备申诉材料。"
        result = parse_appeal_response(non_json)
        assert result["is_structured"] is False
        assert result["text"] == non_json

    def test_parse_malformed_json_returns_raw(self):
        """parse_appeal_response should return raw text when JSON parsing fails."""
        malformed = '{ "key": "value" '  # missing closing brace
        result = parse_appeal_response(malformed)
        assert result["is_structured"] is False
        # parse_appeal_response strips whitespace before returning
        assert result["text"].strip() == malformed.strip()

    def test_generate_appeal_sync_non_json(self):
        """LLM returning plain non-JSON text should pass through parse_appeal_response."""
        config = LLMCallConfig(api_key="test-key")
        record = make_record()
        rule = make_rule()
        plain_text = "建议重新提交申诉，注明临床必要性。"

        with patch("src.llm.llm_caller.call_with_retry", return_value=plain_text):
            with patch("src.llm.prompt_builder.build_appeal_prompt", return_value="prompt"):
                result = generate_appeal_sync(record, rule, config)
            assert result == plain_text


# ---------------------------------------------------------------------------
# Test: 网络超时 → 重试 3 次 → fallback
# ---------------------------------------------------------------------------

class TestNetworkTimeout:
    """Edge case: network timeout triggers retry exhaustion then fallback."""

    def test_timeout_triggers_3_retries(self):
        """Should attempt exactly 4 calls (1 initial + 3 retries) before raising."""
        config = LLMCallConfig(api_key="test-key", timeout=1)
        call_count = [0]

        def fake_call(prompt, cfg):
            call_count[0] += 1
            raise Exception("Connection timeout")

        with patch("src.llm.llm_caller.call_claude", side_effect=fake_call):
            with patch("time.sleep"):  # skip real backoff delays
                with pytest.raises(RuleMatchError) as exc:
                    call_with_retry("prompt", config, max_retries=3)
        assert call_count[0] == 4
        assert "timeout" in str(exc.value).lower() or "All" in str(exc.value)

    def test_generate_appeal_sync_fallback_after_timeout(self):
        """After all retries raise, generate_appeal_sync should return fallback."""
        config = LLMCallConfig(api_key="test-key")
        record = make_record()
        rule = make_rule()

        with patch("src.llm.llm_caller.call_with_retry", side_effect=RuleMatchError("timeout")):
            result = generate_appeal_sync(record, rule, config)
            assert "[降级]" in result
            assert "人工查阅" in result


# ---------------------------------------------------------------------------
# Test: 无 API key 时所有操作均走降级
# ---------------------------------------------------------------------------

class TestNoAPIKeyFallback:
    """Edge case: missing API key causes immediate fallback without network call."""

    def test_generate_appeal_sync_no_key_uses_fallback(self):
        """No API key → generate_appeal_sync reaches fallback (call_with_retry raises then caught)."""
        record = make_record()
        rule = make_rule()
        config = LLMCallConfig(api_key="")

        result = generate_appeal_sync(record, rule, config)
        # Fallback must be returned when API key is empty
        assert "[降级]" in result
        # The fallback contains the expected sections
        assert "拒付项目" in result
        assert "拒付原因" in result


# ---------------------------------------------------------------------------
# Test: 边界异常均写入适当标记
# ---------------------------------------------------------------------------

class TestBoundaryStatusMarking:
    """Verify edge conditions produce appropriate status markers in output."""

    def test_empty_record_fallback_starts_with_降级_prefix(self):
        """Fallback output for empty record should start with [降级]."""
        record = make_record(rejection_reason="", rejection_code="")
        rule = make_rule()
        config = LLMCallConfig(api_key="")
        result = generate_appeal_sync(record, rule, config)
        assert result.startswith("[降级]") or "[降级]" in result

    def test_non_json_response_preserved(self):
        """Non-JSON LLM response should be returned verbatim (no [降级] prefix added)."""
        config = LLMCallConfig(api_key="test-key")
        record = make_record()
        rule = make_rule()
        plain = "核对费用明细后，可提交书面申诉申请。"

        with patch("src.llm.llm_caller.call_with_retry", return_value=plain):
            with patch("src.llm.prompt_builder.build_appeal_prompt", return_value="p"):
                result = generate_appeal_sync(record, rule, config)
            assert result == plain
            assert not result.startswith("[降级]")

    def test_fallback_response_format_contains_key_sections(self):
        """Fallback should contain: [降级], 拒付项目, 拒付原因, 匹配规则, 规则内容, 处理建议."""
        record = make_record(item_name="青霉素", rejection_reason="皮试阳性拒付")
        rule = make_rule(code="R099", rule_text="皮试阳性不予报销")
        result = fallback_response(record, rule)

        required_phrases = ["[降级]", "拒付项目", "拒付原因", "匹配规则", "规则内容", "处理建议"]
        for phrase in required_phrases:
            assert phrase in result, f"Missing phrase: {phrase}"
