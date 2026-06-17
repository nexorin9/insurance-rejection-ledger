"""LLM prompt 构造器：为申诉建议生成构造结构化 prompt。"""
from __future__ import annotations

import tiktoken
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from src.data.parser import RejectionRecord
from src.engine.rule_parser import Rule


@dataclass
class AppealPromptConfig:
    """申诉 prompt 配置。"""
    max_tokens: int = 1024
    temperature: float = 0.3
    rule_constraint: str = (
        "仅使用以下提供的规则信息生成申诉建议，不要编造规则依据。"
        "如规则信息不足以生成有效建议，请明确指出需要补充的内容。"
    )


def build_rule_constraint_section(rule: Rule) -> str:
    """
    生成规则溯源段落：条文编号 + 原文。
    强制 prompt 要求「仅使用规则信息」。
    """
    lines = ["【规则溯源】"]
    if rule.code:
        lines.append(f"规则编号：{rule.code}")
    if rule.rule_text:
        lines.append(f"规则原文：{rule.rule_text}")
    if rule.source:
        lines.append(f"出处：{rule.source}")
    if rule.type:
        lines.append(f"规则类型：{rule.type}")
    if not any([rule.code, rule.rule_text, rule.source, rule.type]):
        lines.append("（未提供规则详细信息）")
    return "\n".join(lines)


def build_fee_detail_section(record: RejectionRecord) -> str:
    """生成费用明细段落。"""
    lines = ["【费用明细】"]
    lines.append(f"日期：{record.date}")
    lines.append(f"科室：{record.dept}")
    lines.append(f"医生：{record.doctor}")
    lines.append(f"项目编码：{record.item_code}")
    lines.append(f"项目名称：{record.item_name}")
    lines.append(f"数量：{record.quantity}")
    lines.append(f"单价：{record.price}")
    lines.append(f"金额：{record.amount}")
    lines.append(f"拒付代码：{record.rejection_code}")
    lines.append(f"拒付原因：{record.rejection_reason}")
    lines.append(f"扣款金额：{record.deduction_amount}")
    return "\n".join(lines)


def build_history_section(examples: Optional[List[Dict[str, Any]]]) -> str:
    """
    生成历史申诉案例段落。
    如无可用案例则返回空字符串。
    """
    if not examples:
        return ""

    lines = ["【历史申诉案例参考】"]
    for i, ex in enumerate(examples[:3], start=1):
        appeal_text = ex.get("appeal_text", "")
        rejection_reason = ex.get("rejection_reason", "")
        result_note = ex.get("result_note", "（结果未知）")
        lines.append(f"\n案例{i}：")
        if rejection_reason:
            lines.append(f"  拒付原因：{rejection_reason}")
        if appeal_text:
            lines.append(f"  申诉建议：{appeal_text[:200]}{'...' if len(appeal_text) > 200 else ''}")
        if result_note:
            lines.append(f"  处理结果：{result_note}")

    return "\n".join(lines)


def build_appeal_prompt(
    record: RejectionRecord,
    matched_rule: Rule,
    classification: str,
    history_examples: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """
    构造完整的 LLM 申诉建议 prompt。
    包含费用明细、规则原文、拒付分类、申诉历史案例。
    强制 prompt 要求「仅使用规则信息生成」。
    """
    config = AppealPromptConfig()

    sections: List[str] = []

    # 头部指令
    sections.append(
        "你是一名医院医保办申诉建议助手。请根据以下拒付记录和匹配规则，"
        "生成一份结构化的申诉建议。\n"
        f"【强制约束】{config.rule_constraint}\n"
    )

    # 分类标签
    sections.append(f"【拒付分类】{classification}\n")

    # 费用明细
    sections.append(build_fee_detail_section(record))
    sections.append("")

    # 规则溯源
    sections.append(build_rule_constraint_section(matched_rule))
    sections.append("")

    # 历史案例（可选）
    if history_examples:
        sections.append(build_history_section(history_examples))
        sections.append("")

    # 输出格式指引
    sections.append(
        "【输出要求】\n"
        "请生成以下结构的申诉建议：\n"
        "1. 申诉要点：（简述申诉核心理由）\n"
        "2. 规则依据：（引用上述规则编号和原文，说明为何不应拒付）\n"
        "3. 补充说明：（如有必要，补充临床必要性说明）\n"
        "4. 建议行动：（建议申诉方式或下一步操作）\n"
    )

    return "\n".join(sections)


def get_prompt_token_count(prompt: str, model: str = "claude-3-haiku-3") -> int:
    """
    估算 prompt 的 token 数量。
    优先使用 tiktoken（cl100k_base 兼容 GPT-4 系列）；无 tiktoken 时按每字符 0.25 token 估算。
    """
    try:
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(prompt))
    except Exception:
        # Fallback: 宽松估算，中文按 0.5 token/字符，英文按 0.25
        count = 0
        for ch in prompt:
            count += 0.5 if ord(ch) > 127 else 0.25
        return int(count)
