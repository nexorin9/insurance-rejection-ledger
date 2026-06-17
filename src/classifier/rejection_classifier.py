"""拒付分类器 — 根据拒付代码前缀将拒付归类为标准标签。"""
from typing import Dict, List, Tuple, Optional
import logging

logger = logging.getLogger(__name__)

# 拒付代码前缀 → 分类标签映射表
CLASSIFIER_RULES: Dict[str, str] = {
    "E001": "限医院级别",
    "E002": "超适应症",
    "E003": "超量使用",
    "E004": "限二级以上使用",
    "E005": "限定用药",
    "E006": "限适应症",
}

# 拒付原因关键词 → 分类标签（备用匹配）
REASON_KEYWORDS: Dict[str, str] = {
    "限二级以上": "限医院级别",
    "限医院级别": "限医院级别",
    "超适应症": "超适应症",
    "适应症不符": "超适应症",
    "超出医保支付限额": "超量使用",
    "超量使用": "超量使用",
    "超出限定用量": "超量使用",
    "限定用药": "限定用药",
    "限适应症": "限适应症",
}


class UnknownRejectionHandler:
    """无匹配分类时的处理器。"""

    UNKNOWN_LABEL = "其他_未知"

    @classmethod
    def handle(cls, rejection_code: Optional[str], rejection_reason: Optional[str]) -> str:
        if rejection_code or rejection_reason:
            logger.warning(
                f"未匹配分类 — rejection_code={rejection_code!r}, rejection_reason={rejection_reason!r}"
            )
        return cls.UNKNOWN_LABEL


def classify_rejection(rejection_code: str, rejection_reason: str) -> str:
    """根据拒付代码和原因返回分类标签。"""
    if not rejection_code and not rejection_reason:
        return UnknownRejectionHandler.UNKNOWN_LABEL

    # 优先按代码前缀匹配
    if rejection_code:
        for prefix, label in CLASSIFIER_RULES.items():
            if rejection_code.startswith(prefix):
                return label
        # 代码不在预定义表，尝试从原因关键词推断
        matched = _match_reason_keyword(rejection_reason)
        if matched:
            return matched

    # 仅用原因关键词匹配
    if rejection_reason:
        matched = _match_reason_keyword(rejection_reason)
        if matched:
            return matched

    return UnknownRejectionHandler.handle(rejection_code, rejection_reason)


def _match_reason_keyword(reason: str) -> Optional[str]:
    """从拒付原因中匹配关键词。"""
    if not reason:
        return None
    for keyword, label in REASON_KEYWORDS.items():
        if keyword in reason:
            return label
    return None


def classify_batch(rejections: List[Dict]) -> List[str]:
    """批量分类拒付记录。"""
    results = []
    for record in rejections:
        code = record.get("rejection_code", "")
        reason = record.get("rejection_reason", "")
        results.append(classify_rejection(code, reason))
    return results


def get_classification_stats(rejections: List[Dict]) -> Dict:
    """统计各分类的数量与占比。"""
    classifications = classify_batch(rejections)
    total = len(classifications)
    if total == 0:
        return {"total": 0, "by_label": {}}

    counts: Dict[str, int] = {}
    for c in classifications:
        counts[c] = counts.get(c, 0) + 1

    by_label = {
        label: {
            "count": count,
            "percentage": round(count / total * 100, 2),
        }
        for label, count in counts.items()
    }

    return {
        "total": total,
        "by_label": by_label,
    }
