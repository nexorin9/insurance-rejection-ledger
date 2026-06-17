"""HTML 报表生成器单元测试。"""
import os
import tempfile
from typing import Any, Dict, List

import pytest

from src.output.html_generator import (
    build_summary_stats,
    build_echarts_pie_chart,
    build_echarts_bar_chart,
    build_data_table,
    inject_print_css,
    generate_html_report,
)


def make_entry(
    id: int = 1,
    date: str = "2025-01-05",
    dept: str = "心内科",
    doctor: str = "张华",
    item_name: str = "注射用盐酸胺碘酮",
    quantity: int = 2,
    amount: float = 257.00,
    rejection_code: str = "E001",
    rejection_reason: str = "限二级以上医院使用",
    deduction_amount: float = 257.00,
    classification: str = "限医院级别",
    appeal_text: str = "建议补充上级医院转诊证明",
) -> Dict[str, Any]:
    """构造测试用台账条目。"""
    return {
        "id": id,
        "date": date,
        "dept": dept,
        "doctor": doctor,
        "item_name": item_name,
        "quantity": quantity,
        "amount": amount,
        "rejection_code": rejection_code,
        "rejection_reason": rejection_reason,
        "deduction_amount": deduction_amount,
        "classification": classification,
        "appeal_text": appeal_text,
    }


class TestBuildSummaryStats:
    def test_total_amount_and_count(self):
        ledger = [
            make_entry(id=1, deduction_amount=100.0),
            make_entry(id=2, deduction_amount=200.0),
            make_entry(id=3, deduction_amount=50.0),
        ]
        stats = build_summary_stats(ledger)
        assert stats["total_amount"] == 350.0
        assert stats["total_count"] == 3

    def test_classification_stats(self):
        ledger = [
            make_entry(id=1, classification="限医院级别", deduction_amount=100.0),
            make_entry(id=2, classification="限医院级别", deduction_amount=150.0),
            make_entry(id=3, classification="超适应症", deduction_amount=80.0),
        ]
        stats = build_summary_stats(ledger)
        assert stats["classification_stats"]["限医院级别"]["amount"] == 250.0
        assert stats["classification_stats"]["限医院级别"]["count"] == 2
        assert stats["classification_stats"]["超适应症"]["amount"] == 80.0
        assert stats["classification_stats"]["超适应症"]["count"] == 1

    def test_dept_stats(self):
        ledger = [
            make_entry(id=1, dept="心内科", deduction_amount=100.0),
            make_entry(id=2, dept="消化内科", deduction_amount=200.0),
            make_entry(id=3, dept="心内科", deduction_amount=50.0),
        ]
        stats = build_summary_stats(ledger)
        assert stats["dept_stats"]["心内科"] == 150.0
        assert stats["dept_stats"]["消化内科"] == 200.0

    def test_empty_ledger(self):
        stats = build_summary_stats([])
        assert stats["total_amount"] == 0.0
        assert stats["total_count"] == 0
        assert stats["classification_stats"] == {}
        assert stats["dept_stats"] == {}


class TestBuildEchartsPieChart:
    def test_contains_echarts_init(self):
        html = build_echarts_pie_chart({"限医院级别": 500.0, "超适应症": 200.0}, "测试饼图")
        assert "echarts.init" in html
        assert "测试饼图" in html
        assert "限医院级别" in html
        assert "500.00" in html

    def test_empty_data(self):
        html = build_echarts_pie_chart({}, "空数据")
        assert "echarts.init" in html


class TestBuildEchartsBarChart:
    def test_contains_echarts_init(self):
        html = build_echarts_bar_chart({"心内科": 300.0, "骨科": 500.0}, "测试柱状图")
        assert "echarts.init" in html
        assert "测试柱状图" in html
        assert "心内科" in html
        assert "骨科" in html

    def test_sorted_by_value(self):
        html = build_echarts_bar_chart({"A": 100.0, "B": 500.0, "C": 300.0}, "排序测试")
        # 排序后 B(500) 应在 C(300) 之前
        b_pos = html.find("B")
        c_pos = html.find("C")
        assert b_pos < c_pos


class TestBuildDataTable:
    def test_renders_headers(self):
        ledger = [make_entry(id=1)]
        html = build_data_table(ledger)
        assert "<th" in html
        assert "日期" in html
        assert "科室" in html
        assert "扣款金额" in html

    def test_renders_rows(self):
        ledger = [make_entry(id=1, dept="心内科", deduction_amount=257.0)]
        html = build_data_table(ledger)
        assert "心内科" in html
        assert "257" in html

    def test_empty_ledger_returns_placeholder(self):
        html = build_data_table([])
        assert "暂无数据" in html

    def test_html_escaping(self):
        ledger = [make_entry(id=1, item_name="<script>alert('xss')</script>")]
        html = build_data_table(ledger)
        # 危险内容应被转义后出现在 <td> 中
        assert "&lt;script&gt;" in html
        # td 元素内的原始内容不应出现（data-key 属性中的 script 字样不计入）
        import re
        td_matches = re.findall(r'<td data-key="item_name">([^<]*)</td>', html)
        assert any("&lt;script&gt;" in m for m in td_matches)
        assert not any("<script>" in m for m in td_matches)


class TestInjectPrintCss:
    def test_contains_print_media(self):
        css = inject_print_css()
        assert "@media print" in css
        assert "page-break-inside: avoid" in css
        assert "A4" in css


class TestGenerateHtmlReport:
    def test_writes_valid_html_file(self):
        ledger = [
            make_entry(id=1, dept="心内科", deduction_amount=257.0, classification="限医院级别"),
            make_entry(id=2, dept="消化内科", deduction_amount=135.6, classification="超适应症"),
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = os.path.join(tmpdir, "report.html")
            generate_html_report(ledger, out_path)

            assert os.path.exists(out_path)
            content = open(out_path, encoding="utf-8").read()
            assert "<!DOCTYPE html>" in content
            assert "医保拒付差异台账报表" in content
            assert "echarts.min.js" in content
            assert "心内科" in content
            assert "257" in content
            assert "@media print" in content

    def test_html_file_readable_by_browser(self):
        ledger = [make_entry(id=1, deduction_amount=100.0)]
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = os.path.join(tmpdir, "report.html")
            generate_html_report(ledger, out_path)
            content = open(out_path, encoding="utf-8").read()
            # 无未替换的模板变量
            assert content.count("{{") == 0
            # HTML 基本结构完整
            assert "<!DOCTYPE html>" in content
            assert "</html>" in content
            assert "<head>" in content
            assert "<body>" in content
            # echarts CDN 已引入
            assert "echarts.min.js" in content
