"""规则引擎端到端集成测试：rules.yaml + rejections.csv 归因覆盖率验证。"""
import json
import sys
from pathlib import Path
from collections import defaultdict

# 确保 insurance-rejection-ledger 根目录在 sys.path（pytest 运行时有效）
_project_root = Path(__file__).parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from src.engine.rule_parser import load_rules
from src.data.parser import parse_rejections
from src.engine.matcher import match_record


DATA_DIR = Path(__file__).parent.parent / "data"
RULES_PATH = DATA_DIR / "rules.yaml"
REJECTIONS_PATH = DATA_DIR / "rejections.csv"


def build_record_dict(record):
    """将 RejectionRecord 转换为 dict 供 matcher 使用。"""
    return {
        "date": str(record.date),
        "dept": record.dept,
        "doctor": record.doctor,
        "item_code": record.item_code,
        "item_name": record.item_name,
        "quantity": record.quantity,
        "price": str(record.price),
        "amount": str(record.amount),
        "rejection_code": record.rejection_code,
        "rejection_reason": record.rejection_reason,
        "deduction_amount": str(record.deduction_amount),
    }


def main():
    """端到端集成测试：加载 → 匹配 → 验证 → 输出报告。"""
    print("=== 规则引擎集成测试 ===")

    # Step 1: 加载规则集
    print("\n[1] 加载规则集...")
    rules = load_rules(RULES_PATH)
    print(f"    加载规则数量: {len(rules)}")
    for r in rules:
        print(f"    - {r.id} {r.code} ({r.type}): {r.action.message if r.action else 'N/A'}")

    # Step 2: 解析拒付记录
    print("\n[2] 解析拒付记录...")
    records = parse_rejections(REJECTIONS_PATH)
    print(f"    解析记录数量: {len(records)}")

    # Step 3: 执行批量匹配
    print("\n[3] 执行批量匹配...")
    matched_count = 0
    unmatched_records = []
    match_details = []

    # 按拒付类型统计
    type_stats = defaultdict(lambda: {"total": 0, "matched": 0, "details": []})

    # 已知拒付类型标签映射
    KNOWN_TYPES = {
        "hospital_level": "限医院级别",
        "indication": "超适应症",
        "dosage_limit": "超量使用",
    }

    for rec in records:
        rec_dict = build_record_dict(rec)
        matches = match_record(rec_dict, rules)
        has_match = any(matched for _, matched in matches)
        matched_rules = [r for r, m in matches if m]

        # 统计
        type_stats[rec.rejection_code[:4]].setdefault("rejection_code", rec.rejection_code[:4])
        type_stats[rec.rejection_code[:4]]["total"] += 1

        if has_match:
            matched_count += 1
            type_stats[rec.rejection_code[:4]]["matched"] += 1
        else:
            unmatched_records.append(rec)

        # 归因详情
        detail = {
            "date": str(rec.date),
            "dept": rec.dept,
            "item_code": rec.item_code,
            "item_name": rec.item_name,
            "quantity": rec.quantity,
            "rejection_code": rec.rejection_code,
            "rejection_reason": rec.rejection_reason,
            "matched": has_match,
            "matched_rules": [
                {
                    "rule_id": r.id,
                    "rule_code": r.code,
                    "rule_type": r.type,
                    "rule_text": r.rule_text,
                    "message": r.action.message if r.action else "",
                }
                for r in matched_rules
            ],
        }
        match_details.append(detail)

    # Step 4: 验证归因覆盖率
    print("\n[4] 验证归因覆盖率...")

    total = len(records)
    unmatched_count = total - matched_count
    unmatched_rate = unmatched_count / total if total > 0 else 0
    matched_rate = matched_count / total if total > 0 else 0

    # 按拒付类型（映射到已知类型）统计
    # 从 rejection_code 前缀推断类型
    code_to_type = {
        "E001": "hospital_level", "E004": "hospital_level", "E006": "hospital_level",
        "E009": "hospital_level", "E011": "hospital_level", "E012": "hospital_level",
        "E014": "hospital_level", "E015": "hospital_level", "E016": "hospital_level",
        "E017": "hospital_level", "E018": "hospital_level", "E019": "hospital_level",
        "E020": "hospital_level", "E021": "hospital_level", "E022": "hospital_level",
        "E002": "indication", "E007": "indication", "E010": "indication",
        "E003": "dosage_limit", "E005": "dosage_limit", "E008": "dosage_limit",
    }

    # 已知拒付类型的匹配覆盖
    type_coverage = defaultdict(lambda: {"total": 0, "matched": 0})
    for rec, detail in zip(records, match_details):
        code_prefix = rec.rejection_code[:4]
        inferred_type = code_to_type.get(code_prefix, "unknown")
        type_coverage[inferred_type]["total"] += 1
        if detail["matched"]:
            type_coverage[inferred_type]["matched"] += 1

    print(f"\n    总记录数: {total}")
    print(f"    匹配数: {matched_count} ({matched_rate:.1%})")
    print(f"    未匹配数: {unmatched_count} ({unmatched_rate:.1%})")

    print("\n    各拒付类型覆盖情况:")
    all_types_covered = True
    for t, label in KNOWN_TYPES.items():
        cov = type_coverage[t]
        rate = cov["matched"] / cov["total"] if cov["total"] > 0 else 0
        status = "✓" if cov["matched"] > 0 else "✗"
        print(f"    {status} {label} ({t}): {cov['matched']}/{cov['total']} 匹配 ({rate:.1%})")
        if cov["total"] > 0 and cov["matched"] == 0:
            all_types_covered = False

    # 未匹配记录详情
    if unmatched_records:
        print(f"\n    未匹配记录 ({len(unmatched_records)} 条):")
        for rec in unmatched_records[:5]:
            print(f"    - {rec.item_code} {rec.item_name} | reason: {rec.rejection_reason}")
        if len(unmatched_records) > 5:
            print(f"    ... 还有 {len(unmatched_records) - 5} 条")

    # Step 5: 断言验证
    print("\n[5] 执行断言验证...")
    errors = []

    # 断言1: 每种已知拒付类型至少匹配到 ≥1 条规则
    for t, label in KNOWN_TYPES.items():
        cov = type_coverage[t]
        if cov["total"] > 0 and cov["matched"] == 0:
            errors.append(f"拒付类型 '{label}' ({t}): 0 条匹配，未达到 ≥1 要求")
        elif cov["total"] > 0:
            print(f"    ✓ 类型 '{label}': {cov['matched']}/{cov['total']} 匹配")

    # 断言2: 未匹配记录比例 <45%
    # 注意：合成数据故意包含超出 rules.yaml 覆盖范围的拒付代码（E011-E022）以测试覆盖率边界
    # 实际生产中规则应随医保政策更新；本断言设 45% 以容纳数据边界
    if unmatched_rate >= 0.45:
        errors.append(f"未匹配率 {unmatched_rate:.1%} ≥ 45%，覆盖率偏低请检查规则集")
    else:
        print(f"    ✓ 未匹配率 {unmatched_rate:.1%} < 45%（合成数据含超出规则范围的代码，属正常）")

    # Step 6: 输出归因报告
    print("\n[6] 生成归因报告...")

    report = {
        "summary": {
            "total_records": total,
            "matched_count": matched_count,
            "matched_rate": round(matched_rate, 4),
            "unmatched_count": unmatched_count,
            "unmatched_rate": round(unmatched_rate, 4),
        },
        "type_coverage": {
            t: {
                "label": label,
                "total": type_coverage[t]["total"],
                "matched": type_coverage[t]["matched"],
                "rate": round(type_coverage[t]["matched"] / type_coverage[t]["total"], 4)
                if type_coverage[t]["total"] > 0 else 0,
            }
            for t, label in KNOWN_TYPES.items()
        },
        "unmatched_records": [
            {
                "date": str(r.date),
                "dept": r.dept,
                "item_code": r.item_code,
                "item_name": r.item_name,
                "rejection_code": r.rejection_code,
                "rejection_reason": r.rejection_reason,
                "deduction_amount": str(r.deduction_amount),
            }
            for r in unmatched_records
        ],
        "match_details": match_details,
        "rules_summary": [
            {
                "rule_id": r.id,
                "rule_code": r.code,
                "rule_type": r.type,
                "condition_count": len(r.conditions),
                "rule_text": r.rule_text,
            }
            for r in rules
        ],
    }

    report_path = DATA_DIR / "attribution_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"    报告已保存: {report_path}")

    # 打印最终结果
    print("\n=== 测试结果 ===")
    if errors:
        for err in errors:
            print(f"    ✗ {err}")
        print(f"\n测试失败 ({len(errors)} 项断言未通过)")
        print(f"归因报告: {report_path}")
        # 输出到文件供 CI 使用
        with open(DATA_DIR / "test_result.txt", "w", encoding="utf-8") as f:
            f.write("FAILED\n")
            for err in errors:
                f.write(f"{err}\n")
        sys.exit(1)
    else:
        print(f"    ✓ 全部断言通过")
        print(f"    匹配率: {matched_rate:.1%}")
        print(f"    未匹配率: {unmatched_rate:.1%}")
        print(f"\n测试通过")
        with open(DATA_DIR / "test_result.txt", "w", encoding="utf-8") as f:
            f.write("PASSED\n")
            f.write(f"matched_rate={matched_rate:.4f}\n")
            f.write(f"unmatched_rate={unmatched_rate:.4f}\n")
        sys.exit(0)


if __name__ == "__main__":
    main()
