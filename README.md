# Insurance Rejection Ledger（医保拒付差异台账分析系统）

## 产品介绍

医保拒付差异台账分析系统 — 面向医院医保办，将拒付数据从「数字报表」转化为「差异台账」，每笔拒付显示费用明细、医保审核规则原文、拒付分类、申诉建议。

核心差异化模块：LLM 申诉生成引擎，覆盖 prompt 构造+规则溯源+降级策略+批处理+合成数据验证+性能基准+质量评估。

## 功能特性

- **CSV 解析与字段归一化**：读取拒付记录，标准化字段格式
- **药品与机构编码映射**：建立编码→名称映射表
- **SQLite 数据库**：支持拒付记录、规则、申诉草稿的 CRUD 操作
- **YAML 规则解析器**：解析医保审核规则
- **规则条件匹配引擎**：核心匹配逻辑，支持数值比较、字符串包含、集合成员判断
- **拒付分类器**：将拒付归类为标准标签（限医院级别/超适应症/超量使用/其他）
- **LLM 申诉生成**：调用 Claude API 生成申诉建议，支持降级策略+重试机制
- **JSON 台账导出**：支持按日期范围/科室/分类筛选
- **HTML 报表生成**：基于 ECharts 展示拒付金额分布
- **Express API**：提供 RESTful 接口
- **Python CLI**：命令行入口

## 技术栈

- **Python**（规则引擎+LLM 集成）
- **Node.js/TypeScript**（API 层）
- **SQLite**（数据库）
- **HTML/ECharts**（报表）

## 快速开始

### 环境要求

- Python 3.9+
- Node.js 18+
- npm

### 一键安装与演示

```bash
pip install -r requirements.txt && npm install && ./demo.sh
```

### 分步安装

```bash
# Python 依赖
pip install -r requirements.txt

# Node.js 依赖
npm install
```

### 分步使用

```bash
# 导入拒付数据
python main.py import --csv data/rejections.csv --rules data/rules.yaml

# 导出 HTML 报表
python main.py export --format html --output ledger.html

# 启动 API 服务
npm run dev

# 运行演示脚本（Linux/Mac）
./demo.sh

# 运行演示脚本（Windows）
./demo.ps1
```

## API 文档

| 端点 | 方法 | 说明 |
|------|------|------|
| /upload | POST | 上传拒付 CSV 文件 |
| /ledger | GET | 查询台账，支持筛选参数 |
| /appeal/:id | GET | 获取申诉建议 |
| /rules | GET | 获取已加载的规则列表 |
| /health | GET | 健康检查 |
| /ready | GET | 就绪检查 |

## 配置说明

### .env.example（环境变量）

复制 `.env.example` 为 `.env`，填入 LLM API 密钥：

```bash
cp .env.example .env
# 编辑 .env，填入 ANTHROPIC_API_KEY
```

| 变量 | 说明 | 示例 |
|------|------|------|
| `ANTHROPIC_API_KEY` | Anthropic Claude API 密钥 | `sk-ant-...` |

> 注意：`.env` 文件包含密钥，**不要**提交到版本控制系统。

### config.yaml（规则与数据库路径）

项目配置文件，位于项目根目录：

```yaml
rules_path: data/rules.yaml   # 医保审核规则文件路径
db_path: data/ledger.db       # SQLite 数据库路径（运行时自动创建）
```

启动 API 服务后，配置文件路径可通过环境变量 `CONFIG_PATH` 覆盖。

## 目录结构

```
insurance-rejection-ledger/
├── src/
│   ├── api/           # Express API
│   ├── cli/          # Python CLI
│   ├── classifier/   # 拒付分类器
│   ├── data/         # 数据解析与数据库
│   ├── engine/       # 规则引擎
│   ├── llm/          # LLM 集成
│   └── output/       # 导出模块
├── data/              # 样例数据
├── tests/             # 测试
├── README.md
├── package.json
├── tsconfig.json
└── requirements.txt
```

## License

MIT

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
