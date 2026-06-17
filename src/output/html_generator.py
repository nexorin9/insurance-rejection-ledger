"""HTML 报表生成器：基于 ledger.json 生成可视化 HTML 报表，使用 ECharts 展示拒付分布。"""
from datetime import datetime
from typing import Any, Dict, List

from src.output.json_exporter import LedgerEntry


def build_summary_stats(ledger: List[Dict[str, Any]]) -> Dict[str, Any]:
    """计算台账汇总统计：总金额、总笔数、各分类金额与笔数、各科室金额。"""
    total_amount = 0.0
    total_count = len(ledger)
    classification_stats: Dict[str, Dict[str, Any]] = {}
    dept_stats: Dict[str, float] = {}

    for entry in ledger:
        amount = float(entry.get("deduction_amount") or 0)
        classification = entry.get("classification", "其他_未知")
        dept = entry.get("dept", "未知科室")

        total_amount += amount

        if classification not in classification_stats:
            classification_stats[classification] = {"amount": 0.0, "count": 0}
        classification_stats[classification]["amount"] += amount
        classification_stats[classification]["count"] += 1

        dept_stats[dept] = dept_stats.get(dept, 0.0) + amount

    return {
        "total_amount": round(total_amount, 2),
        "total_count": total_count,
        "classification_stats": classification_stats,
        "dept_stats": dept_stats,
    }


def build_echarts_pie_chart(data: Dict[str, float], title: str) -> str:
    """生成 ECharts 饼图 HTML 片段（拒付金额按类型分布）。"""
    chart_id = f"pie_{hash(title) & 0xFFFF}"
    items = []
    for name, value in data.items():
        items.append(f'{{ name: "{name}", value: {value:.2f} }}')

    items_json = ", ".join(items)

    return f"""
    <div id="{chart_id}" style="width:100%;height:320px;margin-bottom:16px;"></div>
    <script>
    (function() {{
        var chart = echarts.init(document.getElementById("{chart_id}"));
        chart.setOption({{
            title: {{ text: "{title}", left: "center", textStyle: {{ fontSize: 14, fontWeight: "normal" }} }},
            tooltip: {{ trigger: "item", formatter: "{{b}}: ¥{{c}} ({{d}}%)" }},
            legend: {{ orient: "horizontal", bottom: 0, type: "scroll" }},
            series: [{{
                type: "pie",
                radius: ["35%", "65%"],
                center: ["50%", "45%"],
                avoidLabelOverlap: true,
                itemStyle: {{ borderRadius: 4, borderColor: "#fff", borderWidth: 2 }},
                label: {{ show: true, formatter: "{{b}}: ¥{{c}}" }},
                data: [{items_json}]
            }}]
        }});
        window.addEventListener("resize", function() {{ chart.resize(); }});
    }})();
    </script>"""


def build_echarts_bar_chart(data: Dict[str, float], title: str) -> str:
    """生成 ECharts 柱状图 HTML 片段（各科室拒付金额）。"""
    chart_id = f"bar_{hash(title) & 0xFFFF}"
    names = []
    values = []
    for name, value in sorted(data.items(), key=lambda x: x[1], reverse=True):
        names.append(f'"{name}"')
        values.append(f"{value:.2f}")

    names_json = ", ".join(names)
    values_json = ", ".join(values)

    return f"""
    <div id="{chart_id}" style="width:100%;height:320px;margin-bottom:16px;"></div>
    <script>
    (function() {{
        var chart = echarts.init(document.getElementById("{chart_id}"));
        chart.setOption({{
            title: {{ text: "{title}", left: "center", textStyle: {{ fontSize: 14, fontWeight: "normal" }} }},
            tooltip: {{ trigger: "axis", axisPointer: {{ type: "shadow" }}, formatter: function(params) {{
                return params[0].name + ": ¥" + params[0].value;
            }} }},
            grid: {{ left: "3%", right: "4%", bottom: "3%", containLabel: true }},
            xAxis: {{ type: "category", axisLabel: {{ rotate: 30, interval: 0 }}, data: [{names_json}] }},
            yAxis: {{ type: "value", axisLabel: {{ formatter: function(v) {{ return "¥" + v.toLocaleString(); }} }} }},
            series: [{{
                type: "bar",
                data: [{values_json}],
                itemStyle: {{
                    color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                        {{ offset: 0, color: "#5470C6" }},
                        {{ offset: 1, color: "#91CC75" }}
                    ])
                }},
                barRadius: [4, 4, 0, 0]
            }}]
        }});
        window.addEventListener("resize", function() {{ chart.resize(); }});
    }})();
    </script>"""


def _escape_html(text: str) -> str:
    """简单 HTML 转义。"""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _fmt_amount(v: Any) -> str:
    """格式化金额为字符串。"""
    try:
        return f"¥{float(v):,.2f}"
    except (TypeError, ValueError):
        return "¥0.00"


def build_data_table(ledger: List[Dict[str, Any]]) -> str:
    """生成可排序表格 HTML 片段（含前端排序逻辑）。"""
    if not ledger:
        return "<p>暂无数据</p>"

    headers = [
        ("日期", "date"),
        ("科室", "dept"),
        ("医生", "doctor"),
        ("项目名称", "item_name"),
        ("数量", "quantity"),
        ("费用金额", "amount"),
        ("拒付代码", "rejection_code"),
        ("拒付原因", "rejection_reason"),
        ("扣款金额", "deduction_amount"),
        ("分类", "classification"),
        ("申诉建议", "appeal_text"),
    ]

    header_html = ""
    for label, key in headers:
        header_html += f'<th data-key="{key}" style="cursor:pointer;user-select:none;">{label} <span class="sort-icon">↕</span></th>'

    rows_html = ""
    for i, entry in enumerate(ledger):
        row = ""
        for label, key in headers:
            raw = entry.get(key, "")
            display = _escape_html(str(raw)) if raw else ""
            row += f'<td data-key="{key}">{display}</td>'
        rows_html += f"<tr>{row}</tr>"

    return f"""
    <table id="ledger-table" style="width:100%;border-collapse:collapse;font-size:13px;">
        <thead style="background:#f0f0f0;position:sticky;top:0;z-index:1;">
            <tr>{header_html}</tr>
        </thead>
        <tbody>{rows_html}</tbody>
    </table>
    <script>
    (function() {{
        var table = document.getElementById("ledger-table");
        var tbody = table.querySelector("tbody");
        var headers = table.querySelectorAll("th");
        var currentKey = null;
        var ascending = true;

        function getCellValue(td) {{
            var v = td.getAttribute("data-key");
            if (v === "quantity" || v === "amount" || v === "deduction_amount") {{
                return parseFloat(td.textContent.replace(/[^0-9.-]/g, "")) || 0;
            }}
            return td.textContent.trim();
        }}

        headers.forEach(function(th) {{
            th.addEventListener("click", function() {{
                var key = th.getAttribute("data-key");
                if (currentKey === key) {{
                    ascending = !ascending;
                }} else {{
                    ascending = true;
                    currentKey = key;
                }}
                var rows = Array.from(tbody.querySelectorAll("tr"));
                rows.sort(function(a, b) {{
                    var aVal = getCellValue(a.querySelector('[data-key="' + key + '"]'));
                    var bVal = getCellValue(b.querySelector('[data-key="' + key + '"]'));
                    if (typeof aVal === "number" && typeof bVal === "number") {{
                        return ascending ? aVal - bVal : bVal - aVal;
                    }}
                    return ascending ? String(aVal).localeCompare(String(bVal), "zh") : String(bVal).localeCompare(String(aVal), "zh");
                }});
                rows.forEach(function(r) {{ tbody.appendChild(r); }});
                headers.forEach(function(h) {{ h.classList.remove("sorted-asc", "sorted-desc"); }});
                th.classList.add(ascending ? "sorted-asc" : "sorted-desc");
            }});
        }});
    }})();
    </script>"""


def inject_print_css(report_title: str = "医保拒付差异台账报表", report_date: str = "") -> str:
    """
    注入打印样式（@media print 隐藏按钮/每页标题/页码/分页控制/A4适配）。

    Args:
        report_title: 报表标题（打印时显示在每页顶部）
        report_date: 报表生成日期（打印时显示在每页顶部）
    """
    if not report_date:
        report_date = datetime.now().strftime("%Y-%m-%d")

    return f"""
    <style>
    @page {{
        size: A4;
        margin: 1.5cm 1.2cm 1.8cm 1.2cm;
    }}

    /* ── 打印专用页眉（每页顶部重复） ── */
    @media print {{
        .print-header {{
            display: flex !important;
            justify-content: space-between;
            align-items: baseline;
            border-bottom: 1.5px solid #2c5aa0;
            padding-bottom: 6px;
            margin-bottom: 12px;
        }}
        .print-header .print-title {{
            font-size: 14px;
            font-weight: 700;
            color: #2c5aa0;
        }}
        .print-header .print-meta {{
            font-size: 11px;
            color: #666;
        }}
    }}
    @media screen {{
        .print-header {{ display: none; }}
    }}

    /* ── 基础打印重置 ── */
    @media print {{
        body {{
            font-size: 11px;
            background: #fff;
            padding: 0;
            color: #333;
            font-family: "Microsoft YaHei", "PingFang SC", Arial, sans-serif;
        }}
        .no-print, .stats-cards, .chart-container, .section:first-of-type,
        .classification-summary, .footer {{ display: none !important; }}
        .section {{ box-shadow: none; padding: 0; margin: 0; background: #fff; }}
        .section-title {{ display: none; }}  /* 标题在 print-header 已显示 */

        /* ── 表格 A4 宽度适配（总宽 ≤ 1000px） ── */
        table {{
            font-size: 10px;
            width: 100%;
            max-width: 1000px;
            table-layout: fixed;
            border-collapse: collapse;
        }}
        th, td {{
            padding: 4px 5px;
            border: 1px solid #ccc;
            word-break: break-word;
            overflow-wrap: break-word;
        }}
        th {{
            background: #e8eef7 !important;
            -webkit-print-color-adjust: exact;
            print-color-adjust: exact;
            font-weight: 600;
            white-space: nowrap;
        }}
        /* 宽列（项目名称、申诉建议）限制宽度，避免挤爆 A4 */
        th[data-key="item_name"], td[data-key="item_name"],
        th[data-key="appeal_text"], td[data-key="appeal_text"] {{
            width: 22%;
            max-width: 22%;
        }}
        th[data-key="rejection_reason"], td[data-key="rejection_reason"] {{
            width: 16%;
            max-width: 16%;
        }}
        th[data-key="date"], td[data-key="date"] {{ width: 8%; white-space: nowrap; }}
        th[data-key="dept"], td[data-key="dept"] {{ width: 9%; }}
        th[data-key="doctor"], td[data-key="doctor"] {{ width: 8%; }}
        th[data-key="quantity"], td[data-key="quantity"],
        th[data-key="amount"], td[data-key="amount"],
        th[data-key="deduction_amount"], td[data-key="deduction_amount"] {{
            width: 7%;
            text-align: right;
            white-space: nowrap;
        }}
        th[data-key="rejection_code"], td[data-key="rejection_code"] {{ width: 7%; }}
        th[data-key="classification"], td[data-key="classification"] {{ width: 8%; white-space: nowrap; }}

        /* ── 分页控制：不截断行 ── */
        tr {{ page-break-inside: avoid; page-break-after: auto; }}
        thead tr {{ page-break-after: always; }}  /* 表头每页重复 */

        /* ── 条纹色保留 ── */
        tbody tr:nth-child(even) td {{ background: #f5f7fa; }}
        tbody tr:hover td {{ background: #e8f0fe; }}

        /* ── 页脚页码「第 X 页 共 Y 页」 ── */
        .print-footer {{
            display: block !important;
            position: fixed;
            bottom: 1cm;
            left: 0;
            right: 0;
            text-align: center;
            font-size: 10px;
            color: #999;
        }}
    }}
    @media screen {{
        .print-footer {{ display: none; }}
    }}
    </style>"""


def generate_html_report(ledger: List[Dict[str, Any]], output_path: str) -> None:
    """
    生成完整 HTML 报表文件。

    包含：报表头、汇总统计卡片、饼图（分类分布）、柱状图（科室分布）、可排序表格。
    """
    stats = build_summary_stats(ledger)
    total_amount = stats["total_amount"]
    total_count = stats["total_count"]

    # 饼图数据（按分类）
    pie_data: Dict[str, float] = {
        k: round(v["amount"], 2)
        for k, v in stats["classification_stats"].items()
    }
    pie_chart = build_echarts_pie_chart(pie_data, "拒付金额分布（按类型）")

    # 柱状图数据（按科室）
    bar_data = stats["dept_stats"]
    bar_chart = build_echarts_bar_chart(bar_data, "拒付金额分布（按科室）")

    # 数据表格
    data_table = build_data_table(ledger)

    # 日期变量（先于 print_css 使用）
    today_full = datetime.now().strftime("%Y-%m-%d %H:%M")
    today_date_only = datetime.now().strftime("%Y-%m-%d")

    # 打印样式
    print_css = inject_print_css(report_title="医保拒付差异台账报表", report_date=today_date_only)

    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>医保拒付差异台账报表</title>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>
    {print_css}
    <style>
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{ font-family: "Microsoft YaHei", "PingFang SC", Arial, sans-serif; background: #f5f7fa; padding: 20px; color: #333; }}
        .page-header {{ background: #2c5aa0; color: #fff; padding: 16px 24px; margin-bottom: 20px; border-radius: 6px; }}
        .page-header h1 {{ font-size: 18px; font-weight: 600; }}
        .page-header p {{ font-size: 12px; margin-top: 4px; opacity: 0.85; }}
        .stats-cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin-bottom: 20px; }}
        .stat-card {{ background: #fff; border-radius: 6px; padding: 16px; box-shadow: 0 1px 4px rgba(0,0,0,0.1); }}
        .stat-card .label {{ font-size: 12px; color: #888; margin-bottom: 4px; }}
        .stat-card .value {{ font-size: 22px; font-weight: 700; color: #2c5aa0; }}
        .stat-card .value.danger {{ color: #d93636; }}
        .section {{ background: #fff; border-radius: 6px; padding: 16px; margin-bottom: 16px; box-shadow: 0 1px 4px rgba(0,0,0,0.1); }}
        .section-title {{ font-size: 14px; font-weight: 600; color: #444; margin-bottom: 12px; border-left: 3px solid #2c5aa0; padding-left: 8px; }}
        th {{ background: #eef2ff; padding: 8px 6px; text-align: left; border-bottom: 2px solid #c0c0c0; white-space: nowrap; }}
        td {{ padding: 7px 6px; border-bottom: 1px solid #eee; vertical-align: top; }}
        tr:hover {{ background: #f9f9f9; }}
        .badge {{ display: inline-block; padding: 2px 8px; border-radius: 10px; font-size: 11px; font-weight: 600; }}
        .badge-限医院级别 {{ background: #fff3e0; color: #e65100; }}
        .badge-超适应症 {{ background: #e3f2fd; color: #0d47a1; }}
        .badge-超量使用 {{ background: #f3e5f5; color: #6a1b9a; }}
        .badge-其他_未知 {{ background: #f5f5f5; color: #757575; }}
        .appeal-cell {{ max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
        .sorted-asc .sort-icon::after {{ content: "▲"; color: #2c5aa0; }}
        .sorted-desc .sort-icon::after {{ content: "▼"; color: #2c5aa0; }}
        .chart-container {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
        @media (max-width: 768px) {{ .chart-container {{ grid-template-columns: 1fr; }} }}
        .classification-summary {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }}
        .footer {{ text-align: center; color: #aaa; font-size: 11px; margin-top: 20px; }}
    </style>
</head>
<body>
    <!-- 屏幕显示头 -->
    <div class="page-header">
        <h1>医保拒付差异台账报表</h1>
        <p>生成时间：{today_full} &nbsp;|&nbsp; 共 <strong>{total_count}</strong> 笔拒付记录</p>
    </div>

    <!-- 打印专用页眉（每页顶部） -->
    <div class="print-header">
        <span class="print-title">医保拒付差异台账报表</span>
        <span class="print-meta">{today_date_only} &nbsp;|&nbsp; 共 {total_count} 笔拒付记录</span>
    </div>

    <div class="stats-cards">
        <div class="stat-card">
            <div class="label">拒付总金额</div>
            <div class="value danger">{_fmt_amount(total_amount)}</div>
        </div>
        <div class="stat-card">
            <div class="label">拒付笔数</div>
            <div class="value">{total_count}</div>
        </div>
        <div class="stat-card">
            <div class="label">涉及科室数</div>
            <div class="value">{len(stats["dept_stats"])}</div>
        </div>
        <div class="stat-card">
            <div class="label">拒付类型数</div>
            <div class="value">{len(stats["classification_stats"])}</div>
        </div>
    </div>

    <div class="classification-summary">
        {"".join(
            f'<span class="badge badge-{cls}">{cls}: {_fmt_amount(v["amount"])} ({v["count"]}笔)</span>'
            for cls, v in sorted(stats["classification_stats"].items(), key=lambda x: x[1]["amount"], reverse=True)
        )}
    </div>

    <div class="section">
        <div class="section-title">拒付金额分布</div>
        <div class="chart-container">
            {pie_chart}
            {bar_chart}
        </div>
    </div>

    <div class="section">
        <div class="section-title">拒付明细台账（点击表头排序）</div>
        {data_table}
    </div>

    <div class="footer">
        医保拒付差异台账分析系统 &nbsp;|&nbsp; 仅供内部使用
    </div>

    <!-- 打印专用页脚 -->
    <div class="print-footer">
        第 <span class="page-number"></span> 页 &nbsp;/&nbsp; 共 <span class="total-pages"></span> 页
    </div>
    <script>
    (function() {{
        // 页码由浏览器在打印时自动注入，此处仅作占位符保留结构
        if (!window.matchMedia) return;
    }})();
    </script>
</body>
</html>"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)
