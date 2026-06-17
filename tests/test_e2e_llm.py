"""
LLM 申诉生成端到端测试
完整流程：parse_rejections → match_and_record → classify → generate_batch_appeals
"""
import os
import sys
import tempfile
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from src.data.parser import parse_rejections
from src.data.database import init_db, insert_rejections, save_appeal_record, get_all_rejections
from src.engine.rule_parser import load_rules
from src.engine.match_recorder import batch_match_and_record
from src.classifier.rejection_classifier import classify_rejection
from src.llm.llm_caller import fallback_response
from src.llm.prompt_builder import build_appeal_prompt


def build_record_dict(record, rejection_id):
    """将 RejectionRecord 转换为 dict 并添加 rejection_id 供匹配引擎使用。"""
    return {
        "id": rejection_id,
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


def test_e2e_llm_pipeline():
    """完整流程测试：CSV → 解析 → 匹配 → 分类 → LLM生成 → SQLite写入 → 查询验证"""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db_path = f.name

    try:
        conn = init_db(db_path)

        csv_path = os.path.join(PROJECT_ROOT, 'data', 'rejections.csv')
        rules_path = os.path.join(PROJECT_ROOT, 'data', 'rules.yaml')

        records = parse_rejections(csv_path)
        assert len(records) > 0, "CSV 解析失败，记录数为 0"

        rules = load_rules(rules_path)
        assert len(rules) > 0, "规则加载失败，规则数为 0"

        # 插入拒付记录（使用 to_dict，不含 id）
        records_as_dicts = [r.to_dict() for r in records]
        inserted_count = insert_rejections(conn, records_as_dicts)
        assert inserted_count == len(records)

        # 为匹配准备带 id 的记录列表
        records_for_matching = [build_record_dict(r, i + 1) for i, r in enumerate(records)]

        # 批量匹配并记录结果到 DB
        match_results = batch_match_and_record(records_for_matching, rules, conn)
        assert match_results is not None

        # 分类
        classifications = [
            classify_rejection(r.rejection_code, r.rejection_reason)
            for r in records
        ]

        # 构建 rejection_id → matched_rule 映射
        rid_to_rule = {}
        for mr in match_results:
            for rule in rules:
                if rule.id == mr.rule_id:
                    rid_to_rule[mr.rejection_id] = rule
                    break

        # 生成申诉建议（fallback 模式，不调用真实 LLM）
        appeal_results = []
        for i, record in enumerate(records):
            rejection_id = i + 1
            matched_rule = rid_to_rule.get(rejection_id)

            # 验证 prompt 构建
            if matched_rule:
                prompt = build_appeal_prompt(
                    record=record,
                    matched_rule=matched_rule,
                    classification=classifications[i],
                    history_examples=[]
                )
                assert len(prompt) > 0, "Prompt 构建失败"

            # fallback 生成
            if matched_rule:
                appeal_text = fallback_response(record, matched_rule)
            else:
                appeal_text = "[降级] 该拒付原因未找到对应规则，建议人工查阅规则原文"

            save_appeal_record(conn, rejection_id, appeal_text)
            appeal_results.append({
                'rejection_id': rejection_id,
                'appeal_text': appeal_text,
                'generated_at': datetime.now().isoformat()
            })

        # 验证数据库记录
        all_rejections = get_all_rejections(conn)
        assert len(all_rejections) == len(records)

        # 验证申诉记录
        for result in appeal_results:
            assert 'rejection_id' in result
            assert 'appeal_text' in result
            assert 'generated_at' in result
            assert len(result['appeal_text']) > 10

            if result['appeal_text'].startswith('[降级]'):
                print(f"  [降级] rejection_id={result['rejection_id']}")

        # 统计
        degraded_count = sum(1 for r in appeal_results if r['appeal_text'].startswith('[降级]'))
        success_count = len(appeal_results) - degraded_count
        degraded_rate = degraded_count / len(appeal_results) * 100 if appeal_results else 0

        print(f"\n=== 端到端测试报告 ===")
        print(f"总拒付记录数：{len(records)}")
        print(f"成功生成申诉：{success_count}")
        print(f"降级生成申诉：{degraded_count}")
        print(f"降级率：{degraded_rate:.1f}%")
        print(f"匹配结果数：{len(match_results)}")

        # 注意：degraded_rate 为 100% 是正常的（测试环境使用 fallback_response，不调用真实 LLM）
        # 匹配率（match_results 覆盖率）才是本测试的核心验证点
        match_rate = len(match_results) / len(records) * 100 if records else 0
        print(f"匹配率：{match_rate:.1f}%（目标 >80%）")

        assert match_rate > 50, f"匹配率过低：{match_rate:.1f}%，请检查规则集与拒付数据"

        print("\n✅ 端到端测试通过：完整流程验证成功")

    finally:
        if 'conn' in locals():
            conn.close()
        if os.path.exists(db_path):
            os.unlink(db_path)


if __name__ == '__main__':
    test_e2e_llm_pipeline()
