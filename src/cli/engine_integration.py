"""
CLI 与 Python 引擎集成模块
封装对 parser/matcher/classifier/LLM 模块的调用，支持直接调用和子进程调用两种模式。
"""
import json
import subprocess
import sys
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

# 确保 src 目录在路径中
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.data.parser import parse_rejections, RejectionRecord
from src.engine.rule_parser import load_rules, Rule
from src.engine.match_recorder import batch_match_and_record, MatchResult
from src.classifier.rejection_classifier import classify_batch
from src.llm.batch_generator import generate_batch_appeals, BatchGenerateConfig

__version__ = "1.0.0"


def get_engine_version() -> str:
    """返回引擎版本号。"""
    return __version__


def run_parser(csv_path: str) -> List[RejectionRecord]:
    """
    调用 parser 模块解析 CSV 文件。

    Args:
        csv_path: CSV 文件路径

    Returns:
        List[RejectionRecord]: 解析后的拒付记录列表
    """
    records = parse_rejections(csv_path)
    return records


def run_matcher(
    records: List[Dict[str, Any]],
    rules: List[Rule]
) -> List[MatchResult]:
    """
    调用 matcher 模块对拒付记录执行规则匹配。

    Args:
        records: 拒付记录列表（dict 格式）
        rules: 规则列表

    Returns:
        List[MatchResult]: 匹配结果列表
    """
    # 直接调用需要一个模拟的 conn，这里用 None
    # batch_match_and_record 会创建临时表
    import sqlite3
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "match_temp.db")
        conn = sqlite3.connect(db_path)

        results = batch_match_and_record(records, rules, conn)
        conn.close()

    return results


def run_classifier(records: List[Any]) -> List[str]:
    """
    调用 classifier 模块对拒付记录进行分类。

    Args:
        records: 拒付记录列表（RejectionRecord 或 dict）

    Returns:
        List[str]: 分类标签列表
    """
    # convert to dicts if needed - classify_batch expects List[Dict]
    records_dict = [_record_to_dict(r) for r in records]
    classifications = classify_batch(records_dict)
    return classifications


def run_llm_batch(
    records: List[Any],
    rules: List[Rule],
    config: Optional[BatchGenerateConfig] = None
) -> List[Dict]:
    """
    调用 LLM 模块批量生成申诉建议。

    Args:
        records: 拒付记录列表
        rules: 规则列表
        config: 批处理配置

    Returns:
        List[Dict]: 申诉建议结果列表
    """
    if config is None:
        config = BatchGenerateConfig(concurrency=3)

    results = generate_batch_appeals(records, rules, config)
    return results


def run_pipeline(
    csv_path: str,
    rules_path: str,
    llm_config: Optional[BatchGenerateConfig] = None,
    db_conn: Optional[Any] = None
) -> Dict:
    """
    完整处理管道：解析 CSV → 规则匹配 → 分类 → LLM 生成申诉。

    Args:
        csv_path: 拒付 CSV 文件路径
        rules_path: 医保规则 YAML 文件路径
        llm_config: LLM 批处理配置
        db_conn: 可选的数据库连接（用于传递已有连接）

    Returns:
        Dict: 包含 records, match_results, classifications, llm_results 的完整管道结果
    """
    # 1. 解析 CSV
    records = run_parser(csv_path)

    # 2. 加载规则
    rules = load_rules(rules_path)

    # 3. 规则匹配
    records_dict = [_record_to_dict(r) for r in records]
    match_results = run_matcher(records_dict, rules)

    # 4. 分类
    classifications = run_classifier(records)

    # 5. LLM 生成申诉
    llm_results = run_llm_batch(records, rules, llm_config)

    return {
        "records": records,
        "records_dict": records_dict,
        "match_results": match_results,
        "classifications": classifications,
        "llm_results": llm_results,
    }


def _record_to_dict(record: Any) -> dict:
    """将 RejectionRecord 或 dict 转换为统一字典格式。"""
    if isinstance(record, dict):
        return record
    # RejectionRecord has to_dict() method
    if hasattr(record, "to_dict"):
        return record.to_dict()
    # Fallback: manually extract fields
    return {
        "date": str(getattr(record, "date", "")),
        "dept": str(getattr(record, "dept", "")),
        "doctor": str(getattr(record, "doctor", "")),
        "item_code": str(getattr(record, "item_code", "")),
        "item_name": str(getattr(record, "item_name", "")),
        "quantity": int(getattr(record, "quantity", 0)),
        "price": float(getattr(record, "price", 0.0)),
        "amount": float(getattr(record, "amount", 0.0)),
        "rejection_code": str(getattr(record, "rejection_code", "")),
        "rejection_reason": str(getattr(record, "rejection_reason", "")),
        "deduction_amount": float(getattr(record, "deduction_amount", 0.0)),
    }


# =============================================================================
# 子进程调用模式（IPC）
# =============================================================================

def subprocess_runner(
    cmd: List[str],
    input_json: Optional[Dict] = None,
    timeout: int = 60
) -> Dict:
    """
    通过子进程执行命令，支持 JSON 输入输出。

    Args:
        cmd: 命令列表，如 ["python", "-m", "src.data.parser", "--json"]
        input_json: 输入数据（会被 JSON 序列化）
        timeout: 超时时间（秒）

    Returns:
        Dict: 命令输出的 JSON 解析结果

    Raises:
        RuntimeError: 子进程执行失败或超时
    """
    try:
        input_data = json.dumps(input_json, ensure_ascii=False) if input_json else None

        result = subprocess.run(
            cmd,
            input=input_data,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8"
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"子进程执行失败 (exit {result.returncode}):\n"
                f"stderr: {result.stderr}\n"
                f"stdout: {result.stdout}"
            )

        if not result.stdout.strip():
            return {"status": "ok", "output": None}

        return json.loads(result.stdout)

    except subprocess.TimeoutExpired:
        raise RuntimeError(f"子进程超时（{timeout}秒）: {' '.join(cmd)}")
    except json.JSONDecodeError as e:
        raise RuntimeError(f"JSON 解析失败: {e}\n输出: {result.stdout if result else ''}")
    except Exception as e:
        raise RuntimeError(f"子进程执行异常: {e}")


def run_parser_subprocess(csv_path: str) -> List[Dict]:
    """
    通过子进程调用 parser 模块（进程隔离）。

    Args:
        csv_path: CSV 文件路径

    Returns:
        List[Dict]: 解析后的拒付记录列表（dict 格式）
    """
    # 获取项目根目录
    project_root = Path(__file__).parent.parent.parent
    script_path = project_root / "src" / "data" / "parser.py"

    cmd = [
        sys.executable,
        str(script_path),
        "--csv", csv_path,
        "--json-output"
    ]

    result = subprocess_runner(cmd)
    return result.get("records", [])


def run_matcher_subprocess(
    records: List[Dict],
    rules: List[Dict],
    db_path: Optional[str] = None
) -> List[Dict]:
    """
    通过子进程调用 matcher 模块（进程隔离）。

    Args:
        records: 拒付记录列表
        rules: 规则列表
        db_path: 可选的数据库路径

    Returns:
        List[Dict]: 匹配结果列表
    """
    project_root = Path(__file__).parent.parent.parent
    script_path = project_root / "src" / "engine" / "match_recorder.py"

    cmd = [
        sys.executable,
        str(script_path),
        "--json-output"
    ]

    input_data = {
        "records": records,
        "rules": [_rule_to_dict(r) for r in rules],
        "db_path": db_path
    }

    result = subprocess_runner(cmd, input_data)
    return result.get("match_results", [])


def run_classifier_subprocess(records: List[Dict]) -> List[str]:
    """
    通过子进程调用 classifier 模块（进程隔离）。

    Args:
        records: 拒付记录列表

    Returns:
        List[str]: 分类标签列表
    """
    project_root = Path(__file__).parent.parent.parent
    script_path = project_root / "src" / "classifier" / "rejection_classifier.py"

    cmd = [
        sys.executable,
        str(script_path),
        "--json-output"
    ]

    input_data = {"records": records}
    result = subprocess_runner(cmd, input_data)
    return result.get("classifications", [])


def run_llm_batch_subprocess(
    records: List[Dict],
    rules: List[Dict],
    config: Optional[Dict] = None
) -> List[Dict]:
    """
    通过子进程调用 LLM 批处理模块（进程隔离）。

    Args:
        records: 拒付记录列表
        rules: 规则列表
        config: 批处理配置

    Returns:
        List[Dict]: 申诉建议结果列表
    """
    project_root = Path(__file__).parent.parent.parent
    script_path = project_root / "src" / "llm" / "batch_generator.py"

    cmd = [
        sys.executable,
        str(script_path),
        "--json-output"
    ]

    input_data = {
        "records": records,
        "rules": [_rule_to_dict(r) for r in rules],
        "config": config or {}
    }

    result = subprocess_runner(cmd, input_data, timeout=120)
    return result.get("results", [])


def _rule_to_dict(rule: Any) -> dict:
    """将 Rule 对象转换为字典格式。"""
    if isinstance(rule, dict):
        return rule

    def condition_to_dict(c):
        return {
            "field": c.field,
            "operator": c.operator,
            "value": c.value
        }

    def action_to_dict(a):
        return {
            "action_type": a.action_type,
            "rejection_code": a.rejection_code,
            "message": a.message
        }

    return {
        "id": rule.id,
        "code": rule.code,
        "type": rule.type,
        "conditions": [condition_to_dict(c) for c in rule.conditions] if rule.conditions else [],
        "action": action_to_dict(rule.action) if rule.action else {},
        "rule_text": rule.rule_text,
        "source": rule.source,
    }
