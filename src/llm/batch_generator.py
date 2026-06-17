"""
LLM 申诉批处理模块
批量生成申诉建议，支持进度回调、并发限制、checkpoint 恢复
"""
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from src.data.database import save_appeal_record


@dataclass
class ProgressCallback:
    """进度回调接口"""
    current: int = 0
    total: int = 0
    estimated_time_remaining: Optional[float] = None

    def on_progress(self, current: int, total: int, result: Optional[Dict] = None) -> None:
        """进度更新回调"""
        self.current = current
        self.total = total
        if current > 0:
            elapsed = getattr(self, '_start_time', None)
            if elapsed:
                self.estimated_time_remaining = (time.time() - elapsed) * (total - current) / current


@dataclass
class BatchGenerateConfig:
    """批处理配置"""
    concurrency: int = 3
    timeout_per_call: int = 30
    retry_count: int = 3
    checkpoint_enabled: bool = True


@dataclass
class BatchResult:
    """单条批处理结果"""
    rejection_id: str
    success: bool
    appeal_text: str
    is_fallback: bool = False
    error: Optional[str] = None
    duration_ms: int = 0


def _generate_single_sync(
    record: Any,
    idx: int,
    rules: List[Any],
    config: BatchGenerateConfig
) -> Dict:
    """同步生成单条申诉（线程池调用）"""
    start = time.time()
    try:
        from src.llm.llm_caller import generate_appeal_sync, LLMCallConfig

        llm_config = LLMCallConfig(
            api_key="mock",
            max_tokens=500,
            temperature=0.3,
            timeout=config.timeout_per_call
        )

        matched_rule = None
        if hasattr(record, 'rejection_code'):
            for rule in rules:
                if hasattr(rule, 'code') and rule.code == record.rejection_code:
                    matched_rule = rule
                    break

        appeal_text = generate_appeal_sync(record, matched_rule, llm_config)
        duration_ms = int((time.time() - start) * 1000)

        result = BatchResult(
            rejection_id=str(getattr(record, 'id', idx)),
            success=True,
            appeal_text=appeal_text,
            is_fallback=appeal_text.startswith("[降级]"),
            duration_ms=duration_ms
        )
    except Exception as e:
        duration_ms = int((time.time() - start) * 1000)
        result = BatchResult(
            rejection_id=str(getattr(record, 'id', idx)),
            success=False,
            appeal_text="[降级] 生成失败，请人工处理",
            is_fallback=True,
            error=str(e),
            duration_ms=duration_ms
        )
    return result.__dict__


def generate_batch_appeals(
    records: List[Any],
    rules: List[Any],
    config: BatchGenerateConfig,
    on_progress: Optional[Callable] = None,
    progress: Optional[ProgressCallback] = None
) -> List[Dict]:
    """
    批量生成申诉建议（ThreadPoolExecutor 并发）
    """
    results: List[Dict] = []
    callback = progress or ProgressCallback()
    callback._start_time = time.time()
    total = len(records)

    with ThreadPoolExecutor(max_workers=config.concurrency) as executor:
        futures = {
            executor.submit(_generate_single_sync, record, idx, rules, config): idx
            for idx, record in enumerate(records)
        }

        for future in as_completed(futures):
            idx = futures[future]
            try:
                result = future.result(timeout=config.timeout_per_call + 5)
            except Exception as e:
                result = BatchResult(
                    rejection_id=str(getattr(records[idx], 'id', idx)),
                    success=False,
                    appeal_text="[降级] 生成失败，请人工处理",
                    is_fallback=True,
                    error=str(e),
                    duration_ms=0
                ).__dict__

            results.append(result)

            current = len(results)
            if on_progress:
                on_progress(current, total, result)
            elif hasattr(callback, 'on_progress'):
                callback.on_progress(current, total, result)

    return results


def save_batch_results(conn: Any, results: List[Dict]) -> None:
    """
    批量写入申诉记录到数据库

    Args:
        conn: SQLite 数据库连接
        results: 批处理结果列表
    """
    for result in results:
        save_appeal_record(
            conn,
            rejection_id=result['rejection_id'],
            appeal_text=result['appeal_text']
        )


def resume_from_checkpoint(conn: Any, records: List[Any]) -> List[Dict]:
    """
    从 checkpoint 恢复：跳过已生成申诉的记录

    Args:
        conn: SQLite 数据库连接
        records: 拒付记录列表

    Returns:
        List[Dict]: 需要重新生成的记录列表（未生成申诉的）
    """
    from src.data.database import get_all_rejections

    # 查询已生成申诉的记录
    existing = get_all_rejections(conn)
    existing_ids = {
        r.get('rejection_id') or r.get('id')
        for r in existing
        if r.get('appeal_text')
    }

    # 过滤出未生成的记录
    resume_records = [
        r for r in records
        if str(getattr(r, 'id', None)) not in existing_ids
    ]
    return resume_records


def get_batch_summary(results: List[Dict]) -> Dict:
    """
    生成批次摘要

    Args:
        results: 批处理结果列表

    Returns:
        Dict: 批次摘要统计
    """
    total = len(results)
    if total == 0:
        return {"total": 0, "success": 0, "fallback": 0, "failed": 0}

    success = sum(1 for r in results if r.get('success'))
    fallback = sum(1 for r in results if r.get('is_fallback'))
    failed = total - success

    durations = [r.get('duration_ms', 0) for r in results if 'duration_ms' in r]
    avg_duration = sum(durations) / len(durations) if durations else 0

    return {
        "total": total,
        "success": success,
        "fallback": fallback,
        "failed": failed,
        "success_rate": round(success / total * 100, 2) if total > 0 else 0,
        "fallback_rate": round(fallback / total * 100, 2) if total > 0 else 0,
        "avg_duration_ms": round(avg_duration, 2)
    }
