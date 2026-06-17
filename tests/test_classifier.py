"""拒付分类器单元测试。"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from classifier.rejection_classifier import (
    classify_rejection,
    classify_batch,
    get_classification_stats,
    CLASSIFIER_RULES,
    REASON_KEYWORDS,
    UnknownRejectionHandler,
)


class TestClassifyRejection:
    """classify_rejection 单条分类测试。"""

    def test_e001_limited_hospital_level(self):
        """E001 限医院级别。"""
        assert classify_rejection("E001", "限二级以上医院使用") == "限医院级别"

    def test_e002_over_indication(self):
        """E002 超适应症。"""
        assert classify_rejection("E002", "超适应症用药") == "超适应症"

    def test_e003_over_limit(self):
        """E003 超量使用。"""
        assert classify_rejection("E003", "超出医保支付限额") == "超量使用"

    def test_e004_limited_above_secondary(self):
        """E004 限二级以上使用。"""
        assert classify_rejection("E004", "限二级以上使用") == "限二级以上使用"

    def test_e005_limited_drug(self):
        """E005 限定用药。"""
        assert classify_rejection("E005", "限定用药") == "限定用药"

    def test_e006_limited_indication(self):
        """E006 限适应症。"""
        assert classify_rejection("E006", "限适应症") == "限适应症"

    def test_empty_strings_returns_unknown(self):
        """空字符串返回其他_未知。"""
        assert classify_rejection("", "") == "其他_未知"

    def test_none_inputs_returns_unknown(self):
        """None 输入返回其他_未知。"""
        assert classify_rejection(None, None) == "其他_未知"

    def test_code_matched_priority_over_reason(self):
        """代码前缀匹配优先于原因关键词匹配。"""
        # E001 code + 超适应症 reason → 按代码返回"限医院级别"
        assert classify_rejection("E001", "超适应症用药") == "限医院级别"

    def test_reason_keyword_only(self):
        """仅有原因关键词，无代码。"""
        assert classify_rejection("", "超适应症用药") == "超适应症"
        assert classify_rejection("", "超出医保支付限额") == "超量使用"
        assert classify_rejection("", "限定用药") == "限定用药"

    def test_partial_keyword_match(self):
        """部分关键词匹配。"""
        assert classify_rejection("", "适应症不符") == "超适应症"
        assert classify_rejection("", "超出限定用量") == "超量使用"

    def test_whitespace_only_reason(self):
        """仅空白字符原因。"""
        assert classify_rejection("", "   ") == "其他_未知"

    def test_all_unknown_returns_unknown_handler(self):
        """完全不匹配时走 UnknownRejectionHandler。"""
        assert classify_rejection("X999", "完全无关的原因文本") == "其他_未知"

    def test_code_unknown_reason_matched_by_keyword(self):
        """代码未知但原因关键词可匹配。"""
        assert classify_rejection("E999", "超适应症") == "超适应症"
        assert classify_rejection("E999", "超出医保支付限额") == "超量使用"


class TestClassifyBatch:
    """classify_batch 批量分类测试。"""

    def test_batch_result_count_matches_input(self):
        """批量分类结果数量与输入一致。"""
        records = [
            {"rejection_code": "E001", "rejection_reason": "限二级以上医院使用"},
            {"rejection_code": "E002", "rejection_reason": "超适应症用药"},
            {"rejection_code": "E003", "rejection_reason": "超出医保支付限额"},
        ]
        results = classify_batch(records)
        assert len(results) == 3
        assert results[0] == "限医院级别"
        assert results[1] == "超适应症"
        assert results[2] == "超量使用"

    def test_batch_with_missing_fields(self):
        """批量分类支持缺失字段。"""
        records = [
            {"rejection_code": "E001"},
            {"rejection_reason": "超适应症用药"},
            {},
        ]
        results = classify_batch(records)
        assert len(results) == 3
        assert results[0] == "限医院级别"
        assert results[1] == "超适应症"
        assert results[2] == "其他_未知"

    def test_batch_empty_input(self):
        """空列表输入。"""
        results = classify_batch([])
        assert results == []


class TestGetClassificationStats:
    """get_classification_stats 统计测试。"""

    def test_stats_contains_required_fields(self):
        """统计结果包含分类标签、数量、占比。"""
        records = [
            {"rejection_code": "E001", "rejection_reason": "限二级以上医院使用"},
            {"rejection_code": "E001", "rejection_reason": "限二级以上医院使用"},
            {"rejection_code": "E002", "rejection_reason": "超适应症用药"},
        ]
        stats = get_classification_stats(records)
        assert "total" in stats
        assert "by_label" in stats
        assert stats["total"] == 3

    def test_stats_count_and_percentage(self):
        """统计包含数量和百分比。"""
        records = [
            {"rejection_code": "E001", "rejection_reason": "限二级以上医院使用"},
            {"rejection_code": "E002", "rejection_reason": "超适应症用药"},
        ]
        stats = get_classification_stats(records)
        by_label = stats["by_label"]
        assert "限医院级别" in by_label
        assert by_label["限医院级别"]["count"] == 1
        assert by_label["限医院级别"]["percentage"] == 50.0
        assert "超适应症" in by_label
        assert by_label["超适应症"]["count"] == 1
        assert by_label["超适应症"]["percentage"] == 50.0

    def test_stats_single_classification(self):
        """全为同一类型时的统计。"""
        records = [
            {"rejection_code": "E001", "rejection_reason": "限二级以上医院使用"},
            {"rejection_code": "E001", "rejection_reason": "限二级以上医院使用"},
            {"rejection_code": "E001", "rejection_reason": "限二级以上医院使用"},
        ]
        stats = get_classification_stats(records)
        assert stats["total"] == 3
        assert len(stats["by_label"]) == 1
        assert stats["by_label"]["限医院级别"]["percentage"] == 100.0

    def test_stats_empty_input(self):
        """空输入返回 total=0, by_label={}。"""
        stats = get_classification_stats([])
        assert stats["total"] == 0
        assert stats["by_label"] == {}

    def test_stats_all_unknown(self):
        """全为未知类型时的统计。"""
        records = [
            {"rejection_code": "", "rejection_reason": ""},
            {"rejection_code": None, "rejection_reason": None},
        ]
        stats = get_classification_stats(records)
        assert stats["total"] == 2
        assert "其他_未知" in stats["by_label"]
        assert stats["by_label"]["其他_未知"]["count"] == 2
        assert stats["by_label"]["其他_未知"]["percentage"] == 100.0


class TestUnknownRejectionHandler:
    """UnknownRejectionHandler 测试。"""

    def test_unknown_label_constant(self):
        assert UnknownRejectionHandler.UNKNOWN_LABEL == "其他_未知"

    def test_handle_with_none_inputs(self):
        assert UnknownRejectionHandler.handle(None, None) == "其他_未知"

    def test_handle_with_partial_inputs(self):
        assert UnknownRejectionHandler.handle("E999", None) == "其他_未知"
        assert UnknownRejectionHandler.handle(None, "some reason") == "其他_未知"


class TestClassifierRules:
    """CLASSIFIER_RULES 映射表完整性测试。"""

    def test_e001_to_e006_defined(self):
        """E001-E006 均已定义。"""
        for code in ["E001", "E002", "E003", "E004", "E005", "E006"]:
            assert code in CLASSIFIER_RULES


class TestReasonKeywords:
    """REASON_KEYWORDS 映射表测试。"""

    def test_reason_keywords_coverage(self):
        """关键词覆盖常见拒付原因。"""
        for keyword in ["限二级以上", "超适应症", "超出医保支付限额", "限定用药", "限适应症"]:
            assert keyword in REASON_KEYWORDS


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
