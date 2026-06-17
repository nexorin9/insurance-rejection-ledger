"""Unit tests for llm_caller.py — mock API calls, success/failure/fallback/parse scenarios."""

import pytest
from unittest.mock import patch, MagicMock
from src.llm.llm_caller import (
    LLMCallConfig,
    call_claude,
    call_with_retry,
    fallback_response,
    parse_appeal_response,
    generate_appeal_sync,
)
from src.engine.exceptions import RuleMatchError


class MockMessage:
    """Minimal mock for anthropic.Message.content[0]."""
    def __init__(self, text: str):
        self.text = text


class MockContent:
    """Minimal mock for anthropic.Message.content."""
    def __init__(self, text: str):
        self._text = text

    def __getitem__(self, idx):
        return MockMessage(self._text)


class MockChoice:
    """Minimal mock for anthropic.messages.Message."""
    def __init__(self, text: str):
        self.content = MockContent(text)


class TestCallClaude:
    """Tests for call_claude()."""

    def test_call_claude_success(self):
        """Should return text on successful API call."""
        config = LLMCallConfig(api_key="test-key", model="test-model")
        mock_response = MockChoice("这是一条申诉建议")

        with patch("anthropic.Anthropic") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.messages.create.return_value = mock_response
            mock_client_cls.return_value = mock_client

            result = call_claude("生成申诉建议", config)
            assert result == "这是一条申诉建议"

    def test_call_claude_no_api_key(self):
        """Should raise RuleMatchError when API key is empty."""
        config = LLMCallConfig(api_key="")
        with pytest.raises(RuleMatchError) as exc:
            call_claude("prompt", config)
        assert "API_KEY is not set" in str(exc.value)

    def test_call_claude_empty_response(self):
        """Should raise RuleMatchError on empty response."""
        config = LLMCallConfig(api_key="test-key")
        mock_response = MockChoice("")

        with patch("anthropic.Anthropic") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.messages.create.return_value = mock_response
            mock_client_cls.return_value = mock_client

            with pytest.raises(RuleMatchError) as exc:
                call_claude("prompt", config)
            assert "empty response" in str(exc.value)


class TestCallWithRetry:
    """Tests for call_with_retry()."""

    def test_retry_success_first_attempt(self):
        """Should return on first attempt success."""
        config = LLMCallConfig(api_key="test-key")
        with patch("src.llm.llm_caller.call_claude", return_value="ok"):
            result = call_with_retry("prompt", config, max_retries=3)
            assert result == "ok"

    def test_retry_falls_back_on_eventual_success(self):
        """Should eventually succeed after transient failures."""
        config = LLMCallConfig(api_key="test-key")
        responses = [Exception("transient"), Exception("transient"), "final ok"]
        call_count = [0]

        def fake_call(prompt, cfg):
            val = responses[call_count[0]]
            call_count[0] += 1
            if isinstance(val, Exception):
                raise val
            return val

        with patch("src.llm.llm_caller.call_claude", side_effect=fake_call):
            with patch("time.sleep"):  # skip real delays
                result = call_with_retry("prompt", config, max_retries=3)
            assert result == "final ok"
            assert call_count[0] == 3

    def test_retry_all_fail(self):
        """Should raise RuleMatchError when all attempts fail."""
        config = LLMCallConfig(api_key="test-key")
        with patch("src.llm.llm_caller.call_claude", side_effect=Exception("permanent")):
            with pytest.raises(RuleMatchError) as exc:
                call_with_retry("prompt", config, max_retries=2)
        assert "permanent" in str(exc.value) or "All" in str(exc.value)


class TestFallbackResponse:
    """Tests for fallback_response()."""

    def test_fallback_includes_record_fields(self):
        """Fallback should include item_name, rejection_reason, rule fields."""
        record = {
            "item_name": "阿司匹林",
            "rejection_reason": "限二级以上医院使用",
        }
        rule = {
            "code": "E001",
            "rule_text": "仅限二级以上医疗机构使用",
        }
        result = fallback_response(record, rule)
        assert "[降级]" in result
        assert "阿司匹林" in result
        assert "E001" in result
        assert "二级以上" in result

    def test_fallback_unknown_fields(self):
        """Fallback handles missing fields gracefully."""
        record = {}
        rule = {}
        result = fallback_response(record, rule)
        assert "[降级]" in result
        assert "未知项目" in result
        assert "未知原因" in result


class TestParseAppealResponse:
    """Tests for parse_appeal_response()."""

    def test_parse_valid_json(self):
        """Should detect structured JSON response."""
        json_str = '{"appeal":"建议申诉","reason":"符合规则"}'
        result = parse_appeal_response(json_str)
        assert result["is_structured"] is True
        assert "appeal" in result["text"]

    def test_parse_plain_text(self):
        """Should return plain text as non-structured."""
        text = "这是一段普通文本回复"
        result = parse_appeal_response(text)
        assert result["is_structured"] is False
        assert result["text"] == text

    def test_parse_empty_string(self):
        """Should return fallback message on empty input."""
        result = parse_appeal_response("")
        assert "[降级]" in result["text"]
        assert result["is_structured"] is False

    def test_parse_invalid_json(self):
        """Should return raw text when JSON parsing fails."""
        text = "{ invalid json }"
        result = parse_appeal_response(text)
        assert result["is_structured"] is False
        assert result["text"] == text


class TestGenerateAppealSync:
    """Tests for generate_appeal_sync()."""

    def test_sync_uses_fallback_on_api_failure(self):
        """Should call fallback when LLM call fails."""
        config = LLMCallConfig(api_key="")
        record = {"item_name": "测试", "rejection_reason": "原因"}
        rule = {"code": "R1", "rule_text": "规则"}

        result = generate_appeal_sync(record, rule, config)
        assert "[降级]" in result

    def test_sync_uses_fallback_on_timeout(self):
        """Should use fallback when API times out."""
        config = LLMCallConfig(api_key="test-key")
        record = {"item_name": "测试", "rejection_reason": "原因"}
        rule = {"code": "R1", "rule_text": "规则"}

        with patch("src.llm.llm_caller.call_with_retry", side_effect=Exception("timeout")):
            result = generate_appeal_sync(record, rule, config)
            assert "[降级]" in result

    def test_sync_returns_response_on_success(self):
        """Should return LLM response when API succeeds."""
        config = LLMCallConfig(api_key="test-key")
        record = {"item_name": "测试", "rejection_reason": "原因"}
        rule = {"code": "R1", "rule_text": "规则"}

        with patch("src.llm.llm_caller.call_with_retry", return_value="申诉建议文本"):
            with patch("src.llm.prompt_builder.build_appeal_prompt", return_value="mocked prompt"):
                result = generate_appeal_sync(record, rule, config)
            assert result == "申诉建议文本"
