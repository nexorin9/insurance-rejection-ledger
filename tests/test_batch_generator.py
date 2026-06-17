"""
批处理模块单元测试
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from dataclasses import dataclass
from src.llm.batch_generator import (
    BatchGenerateConfig,
    BatchResult,
    ProgressCallback,
    get_batch_summary,
    generate_batch_appeals,
)


@dataclass
class MockRecord:
    id: str
    rejection_code: str
    rejection_reason: str
    item_name: str


@dataclass
class MockRule:
    code: str
    rule_text: str


class TestBatchGenerateConfig:
    def test_default_config(self):
        config = BatchGenerateConfig()
        assert config.concurrency == 3
        assert config.timeout_per_call == 30
        assert config.retry_count == 3
        assert config.checkpoint_enabled is True

    def test_custom_config(self):
        config = BatchGenerateConfig(concurrency=5, timeout_per_call=60)
        assert config.concurrency == 5
        assert config.timeout_per_call == 60


class TestBatchResult:
    def test_success_result(self):
        result = BatchResult(
            rejection_id="1",
            success=True,
            appeal_text="建议申诉",
            is_fallback=False,
            duration_ms=1500
        )
        assert result.success is True
        assert result.is_fallback is False
        assert result.error is None

    def test_fallback_result(self):
        result = BatchResult(
            rejection_id="2",
            success=True,
            appeal_text="[降级] 建议人工处理",
            is_fallback=True,
            duration_ms=100
        )
        assert result.is_fallback is True
        assert result.appeal_text.startswith("[降级]")

    def test_failure_result(self):
        result = BatchResult(
            rejection_id="3",
            success=False,
            appeal_text="[降级] 生成失败",
            error="API timeout",
            duration_ms=30000
        )
        assert result.success is False
        assert result.error == "API timeout"


class TestProgressCallback:
    def test_callback_initial_state(self):
        cb = ProgressCallback()
        assert cb.current == 0
        assert cb.total == 0

    def test_callback_progress_update(self):
        cb = ProgressCallback()
        cb._start_time = 0
        cb.on_progress(5, 10)
        assert cb.current == 5
        assert cb.total == 10


class TestGetBatchSummary:
    def test_empty_results(self):
        summary = get_batch_summary([])
        assert summary["total"] == 0
        assert summary["success"] == 0

    def test_all_success(self):
        results = [
            {"rejection_id": "1", "success": True, "is_fallback": False, "duration_ms": 100},
            {"rejection_id": "2", "success": True, "is_fallback": False, "duration_ms": 200},
        ]
        summary = get_batch_summary(results)
        assert summary["total"] == 2
        assert summary["success"] == 2
        assert summary["fallback"] == 0
        assert summary["failed"] == 0
        assert summary["success_rate"] == 100.0

    def test_mixed_results(self):
        results = [
            {"rejection_id": "1", "success": True, "is_fallback": False, "duration_ms": 100},
            {"rejection_id": "2", "success": True, "is_fallback": True, "duration_ms": 50},
            {"rejection_id": "3", "success": False, "is_fallback": True, "duration_ms": 0},
        ]
        summary = get_batch_summary(results)
        assert summary["total"] == 3
        assert summary["success"] == 2
        assert summary["fallback"] == 2
        assert summary["failed"] == 1
        assert summary["avg_duration_ms"] == 50.0


class TestGenerateBatchAppeals:
    def test_batch_generate_with_mock_records(self):
        records = [
            MockRecord(id="1", rejection_code="E001", rejection_reason="限二级以上医院", item_name="药品A"),
            MockRecord(id="2", rejection_code="E002", rejection_reason="超适应症", item_name="药品B"),
        ]
        rules = [
            MockRule(code="E001", rule_text="限二级以上医院使用"),
            MockRule(code="E002", rule_text="超适应症用药"),
        ]
        config = BatchGenerateConfig(concurrency=2, timeout_per_call=5)
        results = generate_batch_appeals(records, rules, config)
        assert len(results) == 2
        for r in results:
            assert "rejection_id" in r
            assert "success" in r
            assert "appeal_text" in r
            assert "is_fallback" in r
            assert "duration_ms" in r


class TestConcurrency:
    def test_concurrency_limit(self):
        config = BatchGenerateConfig(concurrency=1)
        assert config.concurrency == 1
        config2 = BatchGenerateConfig(concurrency=10)
        assert config2.concurrency == 10


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
