#!/bin/bash
set -e

echo "=== 医保拒付差异台账分析系统 - 演示 ==="

# Check Python environment
echo "[1/4] 检查 Python 环境..."
python3 --version || python --version

# Import CSV
echo "[2/4] 导入拒付数据..."
python src/cli/main.py import --csv data/rejections.csv --rules data/rules.yaml

# Export HTML
echo "[3/4] 导出 HTML 报表..."
python src/cli/main.py export --format html --output ledger.html

# Verify output
echo "[4/4] 验证输出..."
if [ -f "ledger.html" ]; then
    RECORD_COUNT=$(grep -o '<tr' ledger.html | wc -l)
    echo "✓ ledger.html 已生成，包含 $((RECORD_COUNT-1)) 条记录"
    HAS_ECHARTS=$(grep -c 'echarts' ledger.html || echo "0")
    if [ "$HAS_ECHARTS" -gt 0 ]; then
        echo "✓ ECharts 图表已嵌入"
    else
        echo "⚠ 未检测到 ECharts 图表"
    fi
else
    echo "✗ ledger.html 生成失败"
    exit 1
fi

echo ""
echo "=== 演示完成 ==="
echo "打开 ledger.html 查看报表"
echo "可选：启动 HTTP 服务器 -> python -m http.server 8080"