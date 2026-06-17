"""规则 YAML 与拒付 CSV 数据契约验证。"""
import sys
import os
import csv
import json
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
RULES_YAML_PATH = os.path.join(DATA_DIR, "rules.yaml")
REJECTIONS_CSV_PATH = os.path.join(DATA_DIR, "rejections.csv")
REPORT_PATH = os.path.join(os.path.dirname(__file__), "data_contract_report.json")


def load_rules():
    """加载 rules.yaml，返回规则 code 集合与完整列表。"""
    with open(RULES_YAML_PATH, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    rules = raw.get("rules", [])
    rule_codes = {r["code"] for r in rules}
    return rule_codes, rules


def load_rejection_codes():
    """从 rejections.csv 提取所有唯一的 rejection_code。"""
    codes = set()
    with open(REJECTIONS_CSV_PATH, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            code = row.get("rejection_code", "").strip()
            if code:
                codes.add(code)
    return codes


def build_rejection_type_map():
    """从 rejections.csv 构建 rejection_code → rejection_reason 映射。"""
    reason_map = {}
    with open(REJECTIONS_CSV_PATH, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            code = row.get("rejection_code", "").strip()
            reason = row.get("rejection_reason", "").strip()
            if code and reason and code not in reason_map:
                reason_map[code] = reason
    return reason_map


def count_rejection_records_by_code():
    """统计每个 rejection_code 的记录数量。"""
    counts = {}
    with open(REJECTIONS_CSV_PATH, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            code = row.get("rejection_code", "").strip()
            if code:
                counts[code] = counts.get(code, 0) + 1
    return counts


def run_data_contract_validation():
    """执行数据契约验证，返回报告字典。"""
    rule_codes, rules = load_rules()
    rejection_codes = load_rejection_codes()
    rejection_reason_map = build_rejection_type_map()
    rejection_counts = count_rejection_records_by_code()

    covered_codes = rule_codes & rejection_codes
    uncovered_codes = rejection_codes - rule_codes

    total_records = sum(rejection_counts.values())
    uncovered_records = sum(rejection_counts.get(c, 0) for c in uncovered_codes)
    uncovered_ratio = (uncovered_records / total_records) if total_records > 0 else 0.0

    covered_details = []
    for code in sorted(covered_codes):
        rule = next((r for r in rules if r["code"] == code), None)
        covered_details.append({
            "code": code,
            "reason": rejection_reason_map.get(code, ""),
            "record_count": rejection_counts.get(code, 0),
            "rule_type": rule["type"] if rule else "",
            "rule_text": (rule["rule_text"][:80] + "...") if rule and len(rule.get("rule_text", "")) > 80 else (rule.get("rule_text", "") if rule else ""),
        })

    uncovered_details = []
    for code in sorted(uncovered_codes):
        uncovered_details.append({
            "code": code,
            "reason": rejection_reason_map.get(code, ""),
            "record_count": rejection_counts.get(code, 0),
            "warning": "该拒付类型在 rules.yaml 中未找到对应规则，需补充规则以实现归因覆盖",
        })

    report = {
        "total_rejection_codes": len(rejection_codes),
        "total_rule_codes": len(rule_codes),
        "covered_codes_count": len(covered_codes),
        "uncovered_codes_count": len(uncovered_codes),
        "total_records": total_records,
        "uncovered_records": uncovered_records,
        "uncovered_ratio": round(uncovered_ratio, 4),
        "uncovered_ratio_pct": round(uncovered_ratio * 100, 2),
        "is_uncovered_acceptable": uncovered_ratio < 0.30,
        "covered_details": covered_details,
        "uncovered_details": uncovered_details,
        "rules_by_type": _group_rules_by_type(rules),
    }
    return report


def _group_rules_by_type(rules):
    """将规则按 type 分组统计。"""
    type_map = {}
    for r in rules:
        t = r.get("type", "unknown")
        if t not in type_map:
            type_map[t] = {"type": t, "count": 0, "codes": []}
        type_map[t]["count"] += 1
        type_map[t]["codes"].append(r["code"])
    return list(type_map.values())


def save_report(report, path):
    """将报告写入 JSON 文件。"""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# 验收断言
# ---------------------------------------------------------------------------

def test_data_contract():
    """主测试：验证数据契约覆盖率。"""
    report = run_data_contract_validation()

    # 保存报告
    save_report(report, REPORT_PATH)
    print(f"数据契约报告已写入: {REPORT_PATH}")
    print(f"总拒付类型: {report['total_rejection_codes']}")
    print(f"已覆盖类型: {report['covered_codes_count']}")
    print(f"未覆盖类型: {report['uncovered_codes_count']}")
    print(f"未覆盖率: {report['uncovered_ratio_pct']}%")

    # 断言：未覆盖类型占比 < 30%
    assert report["is_uncovered_acceptable"], (
        f"未覆盖率 {report['uncovered_ratio_pct']}% 超过 30%，需补充规则。"
        f"未覆盖类型: {[d['code'] for d in report['uncovered_details']]}"
    )

    # 断言：rejections.csv 中所有拒付代码均有对应规则
    assert report["uncovered_codes_count"] == 0, (
        f"存在 {report['uncovered_codes_count']} 个未覆盖的拒付类型: "
        f"{[d['code'] for d in report['uncovered_details']]}"
    )

    # 断言：覆盖类型数量等于拒付类型总数
    assert report["covered_codes_count"] == report["total_rejection_codes"], (
        f"覆盖类型数 {report['covered_codes_count']} != 拒付类型总数 {report['total_rejection_codes']}"
    )

    print("数据契约验证通过：所有拒付类型均有对应规则覆盖。")


def test_rule_types_completeness():
    """验证规则类型覆盖了主要的拒付分类。"""
    report = run_data_contract_validation()
    type_counts = {t["type"]: t["count"] for t in report["rules_by_type"]}

    # 至少应包含：hospital_level、indication、dosage_limit 三类
    expected_types = {"hospital_level", "indication", "dosage_limit"}
    actual_types = set(type_counts.keys())

    missing_types = expected_types - actual_types
    assert not missing_types, f"规则类型缺失: {missing_types}"

    print(f"规则类型完整: {type_counts}")


def test_report_json_structure():
    """验证报告 JSON 结构完整。"""
    report = run_data_contract_validation()

    required_keys = [
        "total_rejection_codes", "total_rule_codes", "covered_codes_count",
        "uncovered_codes_count", "total_records", "uncovered_records",
        "uncovered_ratio", "is_uncovered_acceptable",
        "covered_details", "uncovered_details", "rules_by_type",
    ]
    for key in required_keys:
        assert key in report, f"报告缺少字段: {key}"

    # covered_details 每条应包含 code、reason、record_count、rule_type
    for detail in report["covered_details"]:
        for field in ["code", "reason", "record_count", "rule_type"]:
            assert field in detail, f"covered_details 缺少字段: {field}"

    print("报告 JSON 结构验证通过。")


if __name__ == "__main__":
    report = run_data_contract_validation()
    save_report(report, REPORT_PATH)
    print(json.dumps(report, ensure_ascii=False, indent=2))
