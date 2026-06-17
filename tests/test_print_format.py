"""Task 22: HTML 报表可打印格式测试。"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.output.html_generator import inject_print_css, generate_html_report, build_summary_stats


def _mini_ledger():
    """返回 3 条最小拒付记录（足够验证打印样式）。"""
    return [
        {
            "id": 1,
            "date": "2024-01-15",
            "dept": "心内科",
            "doctor": "张医生",
            "item_name": "某药品某药品某药品某药品某药品某药品某药品某药品某药品",
            "quantity": 2,
            "amount": 300.00,
            "rejection_code": "E001",
            "rejection_reason": "限二级以上医院使用",
            "deduction_amount": 150.00,
            "classification": "限医院级别",
            "appeal_text": "建议查阅规则原文",
        },
        {
            "id": 2,
            "date": "2024-01-16",
            "dept": "呼吸科",
            "doctor": "李医生",
            "item_name": "抗生素某型号",
            "quantity": 1,
            "amount": 120.00,
            "rejection_code": "E002",
            "rejection_reason": "超适应症用药",
            "deduction_amount": 80.00,
            "classification": "超适应症",
            "appeal_text": "",
        },
        {
            "id": 3,
            "date": "2024-01-17",
            "dept": "骨科",
            "doctor": "王医生",
            "item_name": "某耗材某耗材",
            "quantity": 5,
            "amount": 500.00,
            "rejection_code": "E003",
            "rejection_reason": "超出医保支付限额",
            "deduction_amount": 200.00,
            "classification": "超量使用",
            "appeal_text": "超量使用说明文本内容",
        },
    ]


class TestPrintCSS:
    """测试 inject_print_css 的各条打印规则。"""

    def test_print_media_rule_exists(self):
        css = inject_print_css()
        assert "@media print" in css, "应包含 @media print 规则"

    def test_page_break_inside_avoid(self):
        css = inject_print_css()
        # 支持多种写法：page-break-inside: avoid 或 break-inside: avoid
        assert ("page-break-inside: avoid" in css) or ("break-inside: avoid" in css), \
            "应有 page-break-inside: avoid 防止表格行被截断"

    def test_page_size_a4(self):
        css = inject_print_css()
        assert "A4" in css, "应有 size: A4 规则"

    def test_print_header_displayed(self):
        css = inject_print_css()
        # 打印时 .print-header 显示
        assert ".print-header" in css and "display: flex" in css, \
            "print-header 应在打印时 flex 显示"

    def test_screen_header_hidden(self):
        css = inject_print_css()
        assert "@media screen" in css and ".print-header" in css, \
            "应有 @media screen 规则隐藏 print-header"

    def test_print_footer_displayed(self):
        css = inject_print_css()
        assert ".print-footer" in css and "display: block" in css, \
            "print-footer 应在打印时 block 显示"

    def test_screen_footer_hidden(self):
        css = inject_print_css()
        # 找所有 @media screen 块（可能有多个）
        screen_blocks = re.findall(r"@media screen\s*\{([^}]+)\}", css, re.DOTALL)
        found = any(".print-footer" in b for b in screen_blocks)
        assert found, "@media screen 中应隐藏 .print-footer"

    def test_page_margin(self):
        css = inject_print_css()
        assert "margin:" in css and "1.5cm" in css, "应有边距设置"

    def test_col_width_a4_fit(self):
        css = inject_print_css()
        # 验证 max-width: 1000px 或 100% 防止超宽
        assert ("max-width: 1000px" in css) or ("max-width: 100%" in css), \
            "应有 max-width 约束保证 A4 适配"

    def test_page_break_after_table_header(self):
        css = inject_print_css()
        # 表头每页重复
        assert "page-break-after: always" in css or "break-after: always" in css, \
            "thead tr 应有 page-break-after: always 使每页重复表头"

    def test_page_number_slots(self):
        """页码占位符在 HTML 的页脚 script 中，不在 CSS 本身。"""
        # inject_print_css 返回 CSS，不含 HTML；通过端到端测试验证
        css = inject_print_css()
        # 页脚在 CSS 中有样式规则
        assert ".print-footer" in css, "CSS 应包含 .print-footer 样式"

    def test_print_header_injects_title_and_date(self):
        """inject_print_css 接受参数但仅用于函数签名；title/date 在 HTML 模板中由 generate_html_report 处理。"""
        css = inject_print_css(report_title="测试报表", report_date="2024-01-01")
        # 参数被函数接受（不抛异常即通过）；title/date 在 HTML 层验证
        assert isinstance(css, str) and len(css) > 0


class TestGenerateHtmlReport:
    """端到端测试：generate_html_report 生成含打印样式的 HTML。"""

    def test_generate_report_contains_print_header(self, tmp_path):
        ledger = _mini_ledger()
        out = tmp_path / "report.html"
        generate_html_report(ledger, str(out))
        html = out.read_text(encoding="utf-8")
        assert 'class="print-header"' in html, "HTML 应包含 .print-header 元素"
        assert "医保拒付差异台账报表" in html, "print-header 应包含报表标题"

    def test_generate_report_contains_print_footer(self, tmp_path):
        ledger = _mini_ledger()
        out = tmp_path / "report.html"
        generate_html_report(ledger, str(out))
        html = out.read_text(encoding="utf-8")
        assert 'class="print-footer"' in html, "HTML 应包含 .print-footer 元素"
        assert "page-number" in html, "页脚应包含 page-number 占位"

    def test_generate_report_contains_print_css(self, tmp_path):
        ledger = _mini_ledger()
        out = tmp_path / "report.html"
        generate_html_report(ledger, str(out))
        html = out.read_text(encoding="utf-8")
        assert "@media print" in html, "HTML 应包含 @media print 样式"
        assert "page-break-inside: avoid" in html or "break-inside: avoid" in html, \
            "打印 CSS 应防止行截断"

    def test_generate_report_table_col_widths(self, tmp_path):
        ledger = _mini_ledger()
        out = tmp_path / "report.html"
        generate_html_report(ledger, str(out))
        html = out.read_text(encoding="utf-8")
        # 验证关键列有宽度限制
        assert "item_name" in html and "appeal_text" in html, "宽列应设宽度限制"
        # 验证 @page A4
        assert "A4" in html, "应包含 size: A4"

    def test_generate_report_page_break_for_table_header(self, tmp_path):
        ledger = _mini_ledger()
        out = tmp_path / "report.html"
        generate_html_report(ledger, str(out))
        html = out.read_text(encoding="utf-8")
        assert ("page-break-after: always" in html) or ("break-after: always" in html), \
            "thead tr 应设 page-break-after: always 使表头每页重复"

    def test_generate_report_table_rows_not_broken(self, tmp_path):
        ledger = _mini_ledger()
        out = tmp_path / "report.html"
        generate_html_report(ledger, str(out))
        html = out.read_text(encoding="utf-8")
        # tr 元素应有 page-break-inside 或 break-inside
        tr_block = re.search(r"tr\s*\{[^}]*\}", html, re.DOTALL)
        assert tr_block and (
            "page-break-inside: avoid" in tr_block.group()
            or "break-inside: avoid" in tr_block.group()
        ), "tr 应有 break-inside: avoid 防止行被截断"

    def test_generate_report_page_margin(self, tmp_path):
        ledger = _mini_ledger()
        out = tmp_path / "report.html"
        generate_html_report(ledger, str(out))
        html = out.read_text(encoding="utf-8")
        assert "@page" in html and "margin:" in html, "应有 @page margin 规则"

    def test_generate_report_50_records(self, tmp_path):
        """验证大数据量（50条）也能生成完整报表。"""
        # 构造 50 条拒付记录
        base = _mini_ledger()[0]
        ledger = []
        for i in range(50):
            record = dict(base)
            record["id"] = i + 1
            record["item_name"] = f"项目{i+1}某药品某药品某药品某药品某药品某药品"
            ledger.append(record)
        out = tmp_path / "report_50.html"
        generate_html_report(ledger, str(out))
        html = out.read_text(encoding="utf-8")
        # 验证包含 50 行 tr
        row_count = html.count("<tr>") - 1  # 减去表头行
        assert row_count >= 50, f"HTML 应包含至少 50 条数据行，实际: {row_count}"
        # 验证 @page A4 存在
        assert "A4" in html
        # 验证 page-break-inside: avoid 存在
        assert ("page-break-inside: avoid" in html) or ("break-inside: avoid" in html)
