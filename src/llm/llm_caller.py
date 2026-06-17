"""LLM API caller with retry, fallback, and response parsing."""

import time
import json
import anthropic
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from src.engine.exceptions import RuleMatchError, DataValidationError


@dataclass
class LLMCallConfig:
    """Configuration for LLM API calls."""
    api_key: str = ""
    api_base: str = "https://api.anthropic.com"
    max_tokens: int = 1024
    temperature: float = 0.3
    timeout: int = 60
    model: str = "claude-sonnet-4-20250514"


def call_claude(prompt: str, config: LLMCallConfig) -> str:
    """Call Claude API with the given prompt.

    Args:
        prompt: The prompt text to send to Claude
        config: LLM call configuration

    Returns:
        The text response from Claude

    Raises:
        RuleMatchError: If the API call fails
    """
    if not config.api_key:
        raise RuleMatchError("ANTHROPIC_API_KEY is not set")

    client = anthropic.Anthropic(
        api_key=config.api_key,
        base_url=config.api_base,
        timeout=config.timeout,
    )

    message = client.messages.create(
        model=config.model,
        max_tokens=config.max_tokens,
        temperature=config.temperature,
        messages=[
            {"role": "user", "content": prompt}
        ],
    )

    if not message.content or not message.content[0].text:
        raise RuleMatchError("Claude API returned empty response")

    return message.content[0].text


def call_with_retry(prompt: str, config: LLMCallConfig, max_retries: int = 3) -> str:
    """Call Claude API with exponential backoff retry.

    Args:
        prompt: The prompt text
        config: LLM call configuration
        max_retries: Maximum number of retry attempts (default 3)

    Returns:
        The text response from Claude

    Raises:
        RuleMatchError: If all retries fail
    """
    last_error = None
    for attempt in range(max_retries + 1):
        try:
            return call_claude(prompt, config)
        except Exception as exc:
            last_error = exc
            if attempt < max_retries:
                wait_time = (2 ** attempt) * 1.0
                time.sleep(wait_time)
            continue

    raise RuleMatchError(f"All {max_retries + 1} attempts failed: {last_error}")


def _get_field(obj: Any, key: str, default: str = "") -> str:
    """从 dict 或 dataclass 对象中安全获取字段值。"""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def fallback_response(record: Any, rule: Any) -> str:
    """Generate a fallback response when LLM is unavailable.

    Args:
        record: The rejection record (dict or dataclass)
        rule: The matched rule (dict or dataclass)

    Returns:
        A structured suggestion template
    """
    item_name = _get_field(record, "item_name", "未知项目")
    rejection_reason = _get_field(record, "rejection_reason", "未知原因")
    rule_text = _get_field(rule, "rule_text", "未找到对应规则原文")
    rule_code = _get_field(rule, "code", "未知")

    suggestion = (
        f"[降级] 建议人工查阅规则原文后处理。\n"
        f"拒付项目：{item_name}\n"
        f"拒付原因：{rejection_reason}\n"
        f"匹配规则：{rule_code}\n"
        f"规则内容：{rule_text}\n"
        f"处理建议：请核对费用明细与规则条件，如符合医保报销条件可准备申诉材料。"
    )
    return suggestion


def parse_appeal_response(response: str) -> Dict[str, Any]:
    """Parse LLM response into structured dict.

    Args:
        response: Raw text response from LLM

    Returns:
        Dict with keys: text (str), is_structured (bool)
        Falls back to raw text if JSON parsing fails.
    """
    text = response.strip()
    if not text:
        return {"text": "[降级] LLM 返回内容为空", "is_structured": False}

    # Try to parse as JSON
    try:
        parsed = json.loads(text)
        return {
            "text": text,
            "is_structured": True,
            "parsed": parsed,
        }
    except (json.JSONDecodeError, TypeError):
        pass

    return {
        "text": text,
        "is_structured": False,
    }


def generate_appeal_sync(
    record: Dict[str, Any],
    matched_rule: Dict[str, Any],
    config: LLMCallConfig,
) -> str:
    """Synchronously generate appeal suggestion with fallback.

    Args:
        record: The rejection record
        matched_rule: The matched rule
        config: LLM call configuration

    Returns:
        Appeal suggestion text
    """
    from src.llm.prompt_builder import build_appeal_prompt

    history_examples: List[Dict[str, str]] = []

    try:
        prompt = build_appeal_prompt(record, matched_rule, "", history_examples)
    except Exception:
        return fallback_response(record, matched_rule)

    try:
        response = call_with_retry(prompt, config, max_retries=3)
    except Exception:
        return fallback_response(record, matched_rule)

    parsed = parse_appeal_response(response)
    return parsed["text"]
