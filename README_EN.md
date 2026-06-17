# Insurance Rejection Ledger

## Product Overview

Insurance Rejection Ledger — a tool for hospital medical insurance offices that transforms rejection data from "digital reports" into a "difference ledger", displaying expense details, original medical insurance audit rules, rejection classifications, and appeal suggestions for each rejection.

Core differentiated module: LLM Appeal Generation Engine, covering prompt construction + rule tracing + degradation strategy + batch processing + synthetic data validation + performance benchmarking + quality evaluation.

## Features

- **CSV Parsing and Field Normalization**: Read rejection records and standardize field formats
- **Drug and Institution Code Mapping**: Build code-to-name mapping tables
- **SQLite Database**: Supports CRUD operations for rejection records, rules, and appeal drafts
- **YAML Rule Parser**: Parses medical insurance audit rules
- **Rule Condition Matching Engine**: Core matching logic, supports numeric comparison, string inclusion, set membership judgment
- **Rejection Classifier**: Categorizes rejections into standard labels (hospital-level limited / off-label / over-quantity / other)
- **LLM Appeal Generation**: Calls Claude API to generate appeal suggestions, with degradation strategy + retry mechanism
- **JSON Ledger Export**: Supports filtering by date range / department / classification
- **HTML Report Generation**: Displays rejection amount distribution based on ECharts
- **Express API**: Provides RESTful interfaces
- **Python CLI**: Command-line entry point

## Tech Stack

- **Python** (rule engine + LLM integration)
- **Node.js/TypeScript** (API layer)
- **SQLite** (database)
- **HTML/ECharts** (reporting)

## Quick Start

### Requirements

- Python 3.9+
- Node.js 18+
- npm

### One-Command Install and Demo

```bash
pip install -r requirements.txt && npm install && ./demo.sh
```

### Step-by-Step Installation

```bash
# Python dependencies
pip install -r requirements.txt

# Node.js dependencies
npm install
```

### Step-by-Step Usage

```bash
# Import rejection data
python main.py import --csv data/rejections.csv --rules data/rules.yaml

# Export HTML report
python main.py export --format html --output ledger.html

# Start API service
npm run dev

# Run demo script (Linux/Mac)
./demo.sh

# Run demo script (Windows)
./demo.ps1
```

## API Documentation

| Endpoint | Method | Description |
|----------|--------|-------------|
| /upload | POST | Upload rejection CSV file |
| /ledger | GET | Query ledger with filter parameters |
| /appeal/:id | GET | Get appeal suggestion |
| /rules | GET | Get loaded rule list |
| /health | GET | Health check |
| /ready | GET | Readiness check |

## Configuration

### .env.example (Environment Variables)

Copy `.env.example` to `.env` and fill in the LLM API key:

```bash
cp .env.example .env
# Edit .env, fill in ANTHROPIC_API_KEY
```

| Variable | Description | Example |
|----------|-------------|---------|
| `ANTHROPIC_API_KEY` | Anthropic Claude API key | `sk-ant-...` |

> Note: The `.env` file contains sensitive keys. **Do not** commit it to version control.

### config.yaml (Rules and Database Path)

Project configuration file, located in the project root:

```yaml
rules_path: data/rules.yaml   # Medical insurance audit rules file path
db_path: data/ledger.db       # SQLite database path (auto-created at runtime)
```

After starting the API service, the configuration file path can be overridden via the `CONFIG_PATH` environment variable.

## Directory Structure

```
insurance-rejection-ledger/
├── src/
│   ├── api/           # Express API
│   ├── cli/          # Python CLI
│   ├── classifier/   # Rejection classifier
│   ├── data/         # Data parsing and database
│   ├── engine/       # Rule engine
│   ├── llm/          # LLM integration
│   └── output/       # Export modules
├── data/              # Sample data
├── tests/             # Tests
├── README.md
├── package.json
├── tsconfig.json
└── requirements.txt
```

## License

MIT

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
