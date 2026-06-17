"""
医保拒付差异台账分析系统 - 命令行入口
支持 import/export/report 子命令
"""
import argparse
import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.data.parser import parse_rejections, RejectionRecord
from src.data.database import init_db, insert_rejections, insert_rules, get_all_rejections
from src.engine.rule_parser import load_rules, Rule, RuleCondition, RuleAction
from src.engine.matcher import match_record
from src.engine.match_recorder import batch_match_and_record, record_match_result
from src.classifier.rejection_classifier import classify_rejection, classify_batch, get_classification_stats
from src.output.json_exporter import export_ledger, save_ledger_json
from src.output.html_generator import generate_html_report


def record_to_dict(record: RejectionRecord) -> dict:
    """Convert RejectionRecord dataclass to dict for database operations."""
    return {
        "date": str(record.date),
        "dept": str(record.dept),
        "doctor": str(record.doctor),
        "item_code": str(record.item_code),
        "item_name": str(record.item_name),
        "quantity": int(record.quantity),
        "price": float(record.price),
        "amount": float(record.amount),
        "rejection_code": str(record.rejection_code),
        "rejection_reason": str(record.rejection_reason),
        "deduction_amount": float(record.deduction_amount),
        "mapped_item_name": str(getattr(record, "mapped_item_name", "")),
        "mapped_institution": str(getattr(record, "mapped_institution", "")),
    }


def rule_to_dict(rule: Rule) -> dict:
    """Convert Rule dataclass to dict for database operations."""
    import json
    # Serialize conditions list to JSON string
    conditions_str = json.dumps([
        {"field": c.field, "operator": c.operator, "value": c.value}
        for c in rule.conditions
    ], ensure_ascii=False) if rule.conditions else "[]"
    # Serialize action to JSON string (RuleAction dataclass)
    if rule.action:
        action_dict = {
            "action_type": rule.action.action_type,
            "rejection_code": rule.action.rejection_code,
            "message": rule.action.message,
        }
        action_str = json.dumps(action_dict, ensure_ascii=False)
    else:
        action_str = "{}"
    return {
        "code": str(rule.code),
        "type": str(rule.type),
        "condition": conditions_str,
        "action": action_str,
        "rule_text": str(rule.rule_text),
        "source": str(rule.source),
    }


def validate_db_exists(db_path: str) -> bool:
    """检查数据库文件是否存在"""
    return os.path.exists(db_path)


def print_summary(data: dict) -> None:
    """格式化输出摘要（对齐列宽）"""
    print("=" * 60)
    print("医保拒付差异台账 - 数据摘要")
    print("=" * 60)

    if "total_records" in data:
        print(f"拒付记录总数：{data['total_records']}")
    if "total_amount" in data:
        print(f"拒付总金额：{data['total_amount']:.2f} 元")
    if "total_deduction" in data:
        print(f"扣款总金额：{data['total_deduction']:.2f} 元")
    if "classification_stats" in data:
        stats = data["classification_stats"]
        if isinstance(stats, dict) and "by_label" in stats:
            print("\n分类统计：")
            print(f"{'分类':<20} {'笔数':<10} {'占比':<10}")
            print("-" * 40)
            for label, info in stats["by_label"].items():
                print(f"{label:<20} {info['count']:<10} {info['percentage']:.1f}%")
        elif isinstance(stats, list):
            print("\n分类统计：")
            print(f"{'分类':<20} {'笔数':<10} {'占比':<10}")
            print("-" * 40)
            for cat, count, pct in stats:
                print(f"{cat:<20} {count:<10} {pct:.1f}%")
    if "matched_records" in data:
        print(f"\n已匹配规则记录：{data['matched_records']}")
    if "unmatched_records" in data:
        print(f"未匹配规则记录：{data['unmatched_records']}")

    print("=" * 60)


def import_cmd(args) -> int:
    """import 子命令：解析 CSV → 写入 SQLite → 输出摘要"""
    csv_path = args.csv
    rules_path = args.rules
    db_path = args.db or "data/ledger.db"

    if not os.path.exists(csv_path):
        print(f"错误：CSV 文件不存在: {csv_path}", file=sys.stderr)
        return 1

    if not os.path.exists(rules_path):
        print(f"错误：规则文件不存在: {rules_path}", file=sys.stderr)
        return 1

    # 确保数据目录存在
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)

    print(f"正在解析 CSV 文件: {csv_path}")
    records = parse_rejections(csv_path)
    print(f"解析到 {len(records)} 条拒付记录")

    print(f"正在解析规则文件: {rules_path}")
    rules = load_rules(rules_path)
    print(f"加载了 {len(rules)} 条规则")

    print(f"正在初始化数据库: {db_path}")
    conn = init_db(db_path)

    print("正在写入拒付记录...")
    records_dict = [record_to_dict(r) for r in records]
    count_rej = insert_rejections(conn, records_dict)
    print(f"写入 {count_rej} 条拒付记录")

    print("正在写入规则...")
    rules_dict = [rule_to_dict(r) for r in rules]
    count_rules = insert_rules(conn, rules_dict)
    print(f"写入 {count_rules} 条规则")

    # 批量匹配并记录
    print("正在匹配规则...")
    match_results = batch_match_and_record(records_dict, rules, conn)
    matched = sum(1 for r in match_results if r is not None)
    print(f"匹配完成：{matched}/{len(records_dict)} 条记录命中规则")

    # 分类统计
    class_stats = get_classification_stats(records_dict)

    # 输出摘要
    total_amount = sum(float(r.amount) for r in records)
    total_deduction = sum(float(r.deduction_amount) for r in records)
    summary = {
        "total_records": len(records),
        "total_amount": total_amount,
        "total_deduction": total_deduction,
        "classification_stats": class_stats,
        "matched_records": matched,
        "unmatched_records": len(records) - matched,
    }

    print_summary(summary)

    conn.close()
    print(f"\n数据已导入数据库: {db_path}")
    return 0


def export_cmd(args) -> int:
    """export 子命令：读取 SQLite → 导出 JSON/HTML → 保存文件"""
    db_path = args.db or "data/ledger.db"
    output_path = args.output
    fmt = args.format

    if not validate_db_exists(db_path):
        print(f"错误：数据库文件不存在: {db_path}", file=sys.stderr)
        print("请先运行 import 命令导入数据", file=sys.stderr)
        return 1

    print(f"正在读取数据库: {db_path}")
    import sqlite3
    conn = sqlite3.connect(db_path)

    filters = {}
    if args.date_from:
        filters["date_from"] = args.date_from
    if args.date_to:
        filters["date_to"] = args.date_to
    if args.dept:
        filters["dept"] = args.dept
    if args.classification:
        filters["classification"] = args.classification

    print("正在导出台账...")
    ledger = export_ledger(conn, filters)
    print(f"导出 {len(ledger)} 条记录")

    if fmt == "json":
        save_ledger_json(ledger, output_path)
        print(f"JSON 台账已保存: {output_path}")
    elif fmt == "html":
        generate_html_report(ledger, output_path)
        print(f"HTML 报表已保存: {output_path}")

    conn.close()
    return 0


def report_cmd(args) -> int:
    """report 子命令：生成摘要统计 → 打印到 stdout"""
    db_path = args.db or "data/ledger.db"

    if not validate_db_exists(db_path):
        print(f"错误：数据库文件不存在: {db_path}", file=sys.stderr)
        print("请先运行 import 命令导入数据", file=sys.stderr)
        return 1

    print(f"正在读取数据库: {db_path}")
    import sqlite3
    conn = sqlite3.connect(db_path)

    rejections = get_all_rejections(conn)

    if not rejections:
        print("数据库中无拒付记录")
        conn.close()
        return 0

    # 计算统计
    total_records = len(rejections)
    total_amount = sum(float(r.get("amount", 0)) for r in rejections)
    total_deduction = sum(float(r.get("deduction_amount", 0)) for r in rejections)

    # 分类统计
    class_stats = get_classification_stats(rejections)

    # 规则匹配统计
    from src.data.database import get_rejection_by_id
    matched = 0
    for r in rejections:
        rid = r.get("id")
        if rid:
            match_sum = None
            try:
                from src.engine.match_recorder import get_match_summary
                match_sum = get_match_summary(conn, rid)
            except Exception:
                pass
            if match_sum and match_sum.get("matched_rules"):
                matched += 1

    summary = {
        "total_records": total_records,
        "total_amount": total_amount,
        "total_deduction": total_deduction,
        "classification_stats": class_stats,
        "matched_records": matched,
        "unmatched_records": total_records - matched,
    }

    print_summary(summary)

    conn.close()
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="医保拒付差异台账分析系统",
        epilog="示例：\n"
               "  python main.py import --csv data/rejections.csv --rules data/rules.yaml\n"
               "  python main.py export --format html --output ledger.html\n"
               "  python main.py report",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # import 子命令
    import_parser = subparsers.add_parser("import", help="导入拒付数据")
    import_parser.add_argument("--csv", required=True, help="拒付 CSV 文件路径")
    import_parser.add_argument("--rules", required=True, help="医保规则 YAML 文件路径")
    import_parser.add_argument("--db", help="数据库文件路径（默认 data/ledger.db）")
    import_parser.set_defaults(func=import_cmd)

    # export 子命令
    export_parser = subparsers.add_parser("export", help="导出台账")
    export_parser.add_argument("--format", required=True, choices=["json", "html"], help="导出格式")
    export_parser.add_argument("--output", required=True, help="输出文件路径")
    export_parser.add_argument("--db", help="数据库文件路径（默认 data/ledger.db）")
    export_parser.add_argument("--date-from", help="起始日期筛选 (YYYY-MM-DD)")
    export_parser.add_argument("--date-to", help="截止日期筛选 (YYYY-MM-DD)")
    export_parser.add_argument("--dept", help="科室筛选")
    export_parser.add_argument("--classification", help="分类筛选")
    export_parser.set_defaults(func=export_cmd)

    # report 子命令
    report_parser = subparsers.add_parser("report", help="生成数据摘要报告")
    report_parser.add_argument("--db", help="数据库文件路径（默认 data/ledger.db）")
    report_parser.add_argument("--date-from", help="起始日期筛选 (YYYY-MM-DD)")
    report_parser.add_argument("--date-to", help="截止日期筛选 (YYYY-MM-DD)")
    report_parser.add_argument("--dept", help="科室筛选")
    report_parser.set_defaults(func=report_cmd)

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return 0

    return args.func(args)


if __name__ == "__main__":
    sys.exit(main() or 0)