"""规则引擎异常类型定义及超时/循环引用防护工具。"""

import functools
import sys
import threading
from typing import Any, Callable

# signal.SIGALRM 仅在 Unix 上可用
_HAS_SIGNAL = sys.platform != "win32"
if _HAS_SIGNAL:
    import signal


class RuleEngineError(Exception):
    """规则引擎基础异常。"""

    pass


class RuleParseError(RuleEngineError):
    """规则解析失败。"""

    pass


class RuleMatchError(RuleEngineError):
    """规则匹配失败。"""

    pass


class DataValidationError(RuleEngineError):
    """数据验证失败。"""

    pass


class RuleEngineTimeoutError(RuleEngineError):
    """规则引擎超时（死循环防护）。"""

    pass


class TimeoutException(Exception):
    """执行超时时抛出的内部异常。"""

    pass


if _HAS_SIGNAL:
    def _timeout_handler(signum: int, frame: Any) -> None:
        raise TimeoutException("执行超时")


def with_timeout(func: Callable[..., Any] = None, max_seconds: int = 5) -> Any:
    """
    超时装饰器。Unix 使用 signal.alarm，Windows 使用 threading。
    支持 @with_timeout 或 @with_timeout(max_seconds=N) 两种调用方式。

    Args:
        func: 被装饰的函数
        max_seconds: 最大执行秒数

    Returns:
        函数返回值

    Raises:
        RuleEngineTimeoutError: 执行超过 max_seconds 时抛出
    """
    def decorator(f: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(f)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if _HAS_SIGNAL:
                # Unix: 使用 signal.alarm
                old_handler = signal.signal(signal.SIGALRM, _timeout_handler)
                signal.alarm(max_seconds)
                try:
                    return f(*args, **kwargs)
                except TimeoutException:
                    raise RuleEngineTimeoutError(
                        f"函数 {f.__name__} 执行超过 {max_seconds} 秒"
                    )
                finally:
                    signal.alarm(0)
                    signal.signal(signal.SIGALRM, old_handler)
            else:
                # Windows: 使用 threading 模拟超时
                result = None
                exc = None

                def target():
                    nonlocal result, exc
                    try:
                        result = f(*args, **kwargs)
                    except Exception as e:
                        exc = e

                t = threading.Thread(target=target)
                t.daemon = True
                t.start()
                t.join(max_seconds)
                if t.is_alive():
                    raise RuleEngineTimeoutError(
                        f"函数 {f.__name__} 执行超过 {max_seconds} 秒"
                    )
                if exc is not None:
                    raise exc
                return result
        return wrapper

    if func is not None:
        # @with_timeout 形式：直接传入函数
        return decorator(func)
    # @with_timeout(max_seconds=N) 形式：返回装饰器
    return decorator


def validate_no_circular_ref(rules: list) -> None:
    """
    检测规则集合是否存在循环引用。

    通过检查规则条件中是否引用自身来判断。

    Args:
        rules: 规则对象列表

    Raises:
        RuleParseError: 当检测到循环引用时抛出
    """
    if not rules:
        return

    rule_ids = {r.id for r in rules}
    rule_id_map = {r.id: r for r in rules}

    for rule in rules:
        _check_rule_circular(rule, rule_id_map, visited=set())


def _check_rule_circular(
    rule, rule_id_map: dict, visited: set, depth: int = 0
) -> None:
    """递归检查单条规则的循环引用。"""
    if depth > 100:
        raise RuleParseError(f"规则 {rule.id} 存在深度过大的嵌套引用（疑似循环）")

    for condition in getattr(rule, "conditions", []):
        # 检查条件中是否引用了已在当前路径上访问过的规则
        ref_id = getattr(condition, "referenced_rule_id", None)
        if ref_id and ref_id in visited:
            raise RuleParseError(
                f"规则 {rule.id} 存在循环引用：{ref_id} 在调用路径中重复出现"
            )
        if ref_id and ref_id in rule_id_map:
            visited.add(ref_id)
            _check_rule_circular(
                rule_id_map[ref_id], rule_id_map, visited, depth + 1
            )
            visited.discard(ref_id)
