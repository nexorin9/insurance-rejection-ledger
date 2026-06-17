"""
CLI 引擎集成测试
验证 src/cli/engine_integration.py 模块的各函数功能
"""
import os
import sys
import tempfile
import json
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.cli.engine_integration import (
    get_engine_version,
    run_parser,
    run_matcher,
    run_classifier,
    run_llm_batch,
    run_pipeline,
    subprocess_runner,
    _record_to_dict,
    _rule_to_dict,
)
from src.engine.rule_parser import load_rules


class TestGetEngineVersion:
    """测试 get_engine_version 函数"""

    def test_returns_string(self):
        version = get_engine_version()
        assert isinstance(version, str)

    def test_version_format(self):
        version = get_engine_version()
        parts = version.split(".")
        assert len(parts) == 3
        for part in parts:
            assert part.isdigit()


class TestRecordToDict:
    """测试 _record_to_dict 辅助函数"""

    def test_convert_dataclass_to_dict(self):
        from src.data.parser import RejectionRecord
        from datetime import date

        record = RejectionRecord(
            date=date(2024, 1, 15),
            dept="内科",
            doctor="张三",
            item_code="A001",
            item_name="药品A",
            quantity=10,
            price=5.0,
            amount=50.0,
            rejection_code="E001",
            rejection_reason="限二级以上医院使用",
            deduction_amount=10.0,
        )

        result = _record_to_dict(record)
        assert isinstance(result, dict)
        assert result["dept"] == "内科"
        assert result["item_code"] == "A001"
        # to_dict() returns str for Decimal fields
        assert result["deduction_amount"] == "10.0"

    def test_convert_already_dict(self):
        input_dict = {"id": 1, "dept": "内科"}
        result = _record_to_dict(input_dict)
        assert result == input_dict


class TestRunParser:
    """测试 run_parser 函数"""

    def test_run_parser_with_valid_csv(self):
        csv_path = PROJECT_ROOT / "data" / "rejections.csv"
        if not csv_path.exists():
            pytest.skip(f"测试数据不存在: {csv_path}")

        records = run_parser(str(csv_path))
        assert isinstance(records, list)
        assert len(records) > 0
        first = records[0]
        assert hasattr(first, "rejection_code")
        assert hasattr(first, "rejection_reason")

    def test_run_parser_file_not_found(self):
        with pytest.raises(Exception):
            run_parser("nonexistent_file.csv")


class TestRunMatcher:
    """测试 run_matcher 函数"""

    def test_run_matcher_returns_list(self):
        csv_path = PROJECT_ROOT / "data" / "rejections.csv"
        rules_path = PROJECT_ROOT / "data" / "rules.yaml"

        if not csv_path.exists() or not rules_path.exists():
            pytest.skip("测试数据不存在")

        from src.engine.rule_parser import load_rules

        records = run_parser(str(csv_path))
        rules = load_rules(str(rules_path))

        records_dict = [_record_to_dict(r) for r in records]
        results = run_matcher(records_dict, rules)

        assert isinstance(results, list)
        for r in results:
            assert hasattr(r, "rejection_id")
            assert hasattr(r, "rule_code")


class TestRunClassifier:
    """测试 run_classifier 函数"""

    def test_run_classifier(self):
        csv_path = PROJECT_ROOT / "data" / "rejections.csv"
        if not csv_path.exists():
            pytest.skip(f"测试数据不存在: {csv_path}")

        records = run_parser(str(csv_path))
        classifications = run_classifier(records)

        assert isinstance(classifications, list)
        assert len(classifications) == len(records)
        for label in classifications:
            assert isinstance(label, str)
            assert len(label) > 0


class TestRunLlmBatch:
    """测试 run_llm_batch 函数"""

    def test_run_llm_batch(self):
        csv_path = PROJECT_ROOT / "data" / "rejections.csv"
        rules_path = PROJECT_ROOT / "data" / "rules.yaml"

        if not csv_path.exists() or not rules_path.exists():
            pytest.skip("测试数据不存在")

        records = run_parser(str(csv_path))
        rules = load_rules(str(rules_path))

        test_records = records[:3]
        test_rules = rules[:2]

        from src.llm.batch_generator import BatchGenerateConfig

        config = BatchGenerateConfig(concurrency=2, timeout_per_call=10)
        results = run_llm_batch(test_records, test_rules, config)

        assert isinstance(results, list)
        assert len(results) == len(test_records)
        for r in results:
            assert "rejection_id" in r
            assert "appeal_text" in r
            assert "success" in r


class TestSubprocessRunner:
    """测试 subprocess_runner 函数"""

    def test_subprocess_runner_basic(self):
        cmd = [
            sys.executable, "-c",
            "import json; print(json.dumps({'status': 'ok', 'value': 42}))"
        ]
        result = subprocess_runner(cmd)
        assert result["status"] == "ok"
        assert result["value"] == 42

    def test_subprocess_runner_with_input(self):
        input_data = {"name": "test", "value": 123}
        cmd = [
            sys.executable, "-c",
            "import sys, json; data=json.load(sys.stdin); print(json.dumps({'received': data}))"
        ]
        result = subprocess_runner(cmd, input_data)
        assert result["received"]["name"] == "test"
        assert result["received"]["value"] == 123

    def test_subprocess_runner_failure(self):
        cmd = [sys.executable, "-c", "import sys; sys.exit(1)"]
        with pytest.raises(RuntimeError) as exc_info:
            subprocess_runner(cmd)
        assert "子进程执行失败" in str(exc_info.value)

    def test_subprocess_runner_timeout(self):
        cmd = [sys.executable, "-c", "import time; time.sleep(10)"]
        with pytest.raises(RuntimeError) as exc_info:
            subprocess_runner(cmd, timeout=1)
        assert "子进程超时" in str(exc_info.value)


class TestRuleToDict:
    """测试 _rule_to_dict 辅助函数"""

    def test_convert_rule_to_dict(self):
        from src.engine.rule_parser import parse_yaml_rule

        yaml_dict = {
            "id": "rule_001",
            "code": "E001",
            "type": "hospital_level",
            "conditions": [
                {"field": "item_code", "operator": "==", "value": "A001"}
            ],
            "action": {
                "action_type": "reject",
                "rejection_code": "E001",
                "message": "限二级以上医院使用"
            },
            "rule_text": "仅限二级以上医疗机构使用",
            "source": "医保规则集V1"
        }

        rule = parse_yaml_rule(yaml_dict)
        result = _rule_to_dict(rule)

        assert isinstance(result, dict)
        assert result["code"] == "E001"
        assert result["type"] == "hospital_level"
        assert len(result["conditions"]) == 1


class TestRunPipeline:
    """测试 run_pipeline 完整管道"""

    def test_run_pipeline_end_to_end(self):
        csv_path = PROJECT_ROOT / "data" / "rejections.csv"
        rules_path = PROJECT_ROOT / "data" / "rules.yaml"

        if not csv_path.exists() or not rules_path.exists():
            pytest.skip("测试数据不存在")

        from src.llm.batch_generator import BatchGenerateConfig

        config = BatchGenerateConfig(concurrency=2, timeout_per_call=10)
        result = run_pipeline(str(csv_path), str(rules_path), llm_config=config)

        assert "records" in result
        assert "match_results" in result
        assert "classifications" in result
        assert "llm_results" in result
        assert len(result["records"]) > 0
        assert len(result["classifications"]) == len(result["records"])


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
