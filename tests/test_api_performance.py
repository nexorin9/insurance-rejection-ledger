"""
API Performance & Concurrency Test using autocannon.

Requirements:
- Node.js API server running on localhost:3000
- autocannon installed (npm install autocannon)

Metrics measured:
- p50/p95/p99 response time
- error rate
- throughput (requests/sec)

Assertions:
- p99 < 500ms
- error rate < 1%
"""

import json
import os
import subprocess
import sys
import time
import tempfile
import shutil
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))


def find_available_port(start=4500, max_attempts=100):
    """Find an available port starting from start (default 4500 to avoid common ports)."""
    import socket
    for port in range(start, start + max_attempts):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.bind(("127.0.0.1", port))
            s.close()
            return port
        except OSError:
            continue
    raise RuntimeError("No available port found")


def load_csv_records(csv_path: str) -> list:
    """Load rejection records from CSV for seeding."""
    import csv
    records = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            records.append({
                "date": row["date"],
                "dept": row["dept"],
                "doctor": row["doctor"],
                "item_code": row["item_code"],
                "item_name": row["item_name"],
                "quantity": int(row["quantity"]),
                "price": float(row["price"]),
                "amount": float(row["amount"]),
                "rejection_code": row["rejection_code"],
                "rejection_reason": row["rejection_reason"],
                "deduction_amount": float(row["deduction_amount"]),
                "mapped_item_name": "",
                "mapped_institution": "",
            })
    return records


def seed_db(db_path: str, records: list) -> None:
    """Seed SQLite DB with rejection records."""
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS rejections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT, dept TEXT, doctor TEXT, item_code TEXT, item_name TEXT,
            quantity INTEGER, price REAL, amount REAL,
            rejection_code TEXT, rejection_reason TEXT, deduction_amount REAL,
            mapped_item_name TEXT DEFAULT '', mapped_institution TEXT DEFAULT ''
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE, type TEXT, condition TEXT, action TEXT,
            rule_text TEXT, source TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS appeal_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rejection_id INTEGER, appeal_text TEXT, generated_at TEXT,
            FOREIGN KEY (rejection_id) REFERENCES rejections(id)
        )
    """)
    for r in records:
        conn.execute(
            """INSERT INTO rejections
               (date, dept, doctor, item_code, item_name, quantity, price, amount,
                rejection_code, rejection_reason, deduction_amount, mapped_item_name, mapped_institution)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [r["date"], r["dept"], r["doctor"], r["item_code"], r["item_name"],
             r["quantity"], r["price"], r["amount"], r["rejection_code"],
             r["rejection_reason"], r["deduction_amount"], r["mapped_item_name"],
             r["mapped_institution"]]
        )
    conn.commit()
    conn.close()


def start_api_server(port: int, db_path: str) -> subprocess.Popen:
    """Start the API server as a background process."""
    env = os.environ.copy()
    env["PORT"] = str(port)
    env["DB_PATH"] = db_path
    env["RULES_PATH"] = str(PROJECT_ROOT / "data" / "rules.yaml")

    build_dist = PROJECT_ROOT / "dist" / "api" / "server.js"
    if build_dist.exists():
        proc = subprocess.Popen(
            ["node", str(build_dist)],
            env=env,
            cwd=str(PROJECT_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        # Fallback: use ts-node directly
        proc = subprocess.Popen(
            ["npx", "ts-node", "src/api/server.ts"],
            env=env,
            cwd=str(PROJECT_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return proc


def wait_for_server(url: str, timeout: int = 30) -> bool:
    """Wait for server to respond on /health endpoint."""
    import urllib.request
    import urllib.error
    start = time.time()
    while time.time() - start < timeout:
        try:
            req = urllib.request.Request(f"{url}/health", method="GET")
            with urllib.request.urlopen(req, timeout=2) as resp:
                if resp.status == 200:
                    return True
        except (urllib.error.URLError, Exception):
            pass
        time.sleep(0.5)
    return False


def run_autocannon(url: str, duration: int = 10, connections: int = 100) -> dict:
    """Run autocannon load test and return parsed JSON results."""
    json_output = tempfile.mktemp(suffix=".json")

    try:
        autocannon_js = str(PROJECT_ROOT / "node_modules" / "autocannon" / "autocannon.js")
        cmd = [
            "node",
            autocannon_js,
            "-d", str(duration),
            "-c", str(connections),
            "-j",
            url,
        ]

        # Write stdout to file to avoid encoding issues on Windows
        with open(json_output, "w", encoding="utf-8", errors="replace") as f:
            proc = subprocess.Popen(
                cmd,
                cwd=str(PROJECT_ROOT),
                stdout=f,
                stderr=subprocess.DEVNULL,
            )
            proc.wait(timeout=duration + 30)

        # Parse the last JSON object from the output file
        with open(json_output, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()

        lines = [l.strip() for l in content.splitlines() if l.strip()]
        json_result = None
        for line in reversed(lines):
            try:
                json_result = json.loads(line)
                break
            except (json.JSONDecodeError, TypeError):
                continue

        if json_result is None:
            raise RuntimeError(f"No JSON found in autocannon output: {content[:500]}")

        return json_result
    except subprocess.TimeoutExpired:
        raise RuntimeError("autocannon timed out")
    except RuntimeError:
        raise
    except Exception as e:
        raise RuntimeError(f"autocannon failed: {e}")
    finally:
        if os.path.exists(json_output):
            os.unlink(json_output)


def extract_metrics(result: dict) -> dict:
    """Extract key metrics from autocannon result."""
    latency = result.get("latency", {})
    errors = result.get("errors", 0)
    non2xx = result.get("non2xx", 0)
    requests_total = result.get("requests", {}).get("total", 0)

    error_rate = 0.0
    if requests_total > 0:
        error_rate = (errors + non2xx) / requests_total

    throughput = result.get("throughput", {})
    bytes_per_second = throughput.get("mean", 0) if isinstance(throughput, dict) else 0

    return {
        "p50_ms": latency.get("p50", 0),
        "p95_ms": latency.get("p95", latency.get("p97_5", 0)),
        "p99_ms": latency.get("p99", 0),
        "errors": errors,
        "non2xx": non2xx,
        "error_rate": error_rate,
        "requests_total": requests_total,
        "requests_per_sec": result.get("requests", {}).get("mean", 0),
        "bytes_per_second": bytes_per_second,
    }


def run_performance_test(port: int) -> dict:
    """Run the full performance test pipeline."""
    db_path = str(PROJECT_ROOT / "data" / "perf_test.db")

    # Clean up any existing test DB
    if os.path.exists(db_path):
        os.unlink(db_path)

    # Seed DB with data
    csv_path = PROJECT_ROOT / "data" / "rejections.csv"
    if csv_path.exists():
        records = load_csv_records(str(csv_path))
        seed_db(db_path, records)

    # Start server
    server_proc = start_api_server(port, db_path)
    server_url = f"http://127.0.0.1:{port}"

    try:
        # Wait for server
        if not wait_for_server(server_url):
            raise RuntimeError(f"Server did not start in time on {server_url}")

        # Run autocannon against /ledger endpoint
        print(f"Running autocannon load test against {server_url}/ledger ...")
        ac_result = run_autocannon(f"{server_url}/ledger", duration=10, connections=100)

    finally:
        # Always kill the server
        server_proc.terminate()
        try:
            server_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server_proc.kill()
            server_proc.wait()
        # Clean up test DB
        if os.path.exists(db_path):
            os.unlink(db_path)

    metrics = extract_metrics(ac_result)

    # Build performance report
    report = {
        "test_config": {
            "endpoint": f"{server_url}/ledger",
            "duration_sec": 10,
            "connections": 100,
            "port": port,
        },
        "metrics": metrics,
        "assertions": {
            "p99_under_500ms": metrics["p99_ms"] < 500,
            "error_rate_under_1pct": metrics["error_rate"] < 0.01,
        },
        "raw_autocannon": ac_result,
    }

    return report


def main():
    port = find_available_port()
    print(f"Starting API performance test on port {port}...")

    try:
        report = run_performance_test(port)
    except Exception as e:
        print(f"FAIL: Performance test crashed: {e}", file=sys.stderr)
        sys.exit(1)

    # Write JSON report
    report_path = PROJECT_ROOT / "tests" / "api_performance_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print(f"\nPerformance Report:")
    print(f"  p50 latency:  {report['metrics']['p50_ms']:.2f} ms")
    print(f"  p95 latency:  {report['metrics']['p95_ms']:.2f} ms")
    print(f"  p99 latency:  {report['metrics']['p99_ms']:.2f} ms")
    print(f"  error rate:   {report['metrics']['error_rate']*100:.2f}%")
    print(f"  throughput:   {report['metrics']['requests_per_sec']:.2f} req/s")
    print(f"\nAssertions:")
    print(f"  p99 < 500ms:    {'PASS' if report['assertions']['p99_under_500ms'] else 'FAIL'}")
    print(f"  error < 1%:     {'PASS' if report['assertions']['error_rate_under_1pct'] else 'FAIL'}")
    print(f"\nFull report: {report_path}")

    # Exit with non-zero if any assertion failed
    all_pass = all(report["assertions"].values())
    if not all_pass:
        print("\nFAIL: Some assertions did not pass.", file=sys.stderr)
        sys.exit(1)

    print("\nPASS: All performance assertions passed.")
    sys.exit(0)


if __name__ == "__main__":
    main()
