# 医保拒付差异台账分析系统 - 演示脚本

$ErrorActionPreference = "Stop"

Write-Host "=== 医保拒付差异台账分析系统 - 演示 ===" -ForegroundColor Cyan

# Check Python environment
Write-Host "[1/4] 检查 Python 环境..." -ForegroundColor Yellow
try {
    $pythonVersion = python --version 2>&1
    Write-Host "  $pythonVersion" -ForegroundColor Green
} catch {
    Write-Host "  Python 未找到，请确保 Python 已安装并加入 PATH" -ForegroundColor Red
    exit 1
}

# Import CSV
Write-Host "[2/4] 导入拒付数据..." -ForegroundColor Yellow
python src/cli/main.py import --csv data/rejections.csv --rules data/rules.yaml
if ($LASTEXITCODE -ne 0) { throw "导入失败" }
Write-Host "  导入完成" -ForegroundColor Green

# Export HTML
Write-Host "[3/4] 导出 HTML 报表..." -ForegroundColor Yellow
python src/cli/main.py export --format html --output ledger.html
if ($LASTEXITCODE -ne 0) { throw "导出失败" }
Write-Host "  导出完成" -ForegroundColor Green

# Verify output
Write-Host "[4/4] 验证输出..." -ForegroundColor Yellow
if (Test-Path "ledger.html") {
    $htmlContent = Get-Content "ledger.html" -Raw -Encoding UTF8
    $recordCount = ([regex]::Matches($htmlContent, '<tr')).Count
    Write-Host "  ledger.html 已生成，包含 $($recordCount - 1) 条记录" -ForegroundColor Green

    if ($htmlContent -match 'echarts') {
        Write-Host "  ECharts 图表已嵌入" -ForegroundColor Green
    } else {
        Write-Host "  未检测到 ECharts 图表" -ForegroundColor DarkYellow
    }
} else {
    Write-Host "  ledger.html 生成失败" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "=== 演示完成 ===" -ForegroundColor Cyan
Write-Host "打开 ledger.html 查看报表"
Write-Host "可选：启动 HTTP 服务器 -> python -m http.server 8080"