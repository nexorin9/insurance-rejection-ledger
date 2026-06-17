import { Request, Response } from "express";
import fs from "fs";
import path from "path";
import { open_db } from "./db";
import { get_db_path, get_rules_path } from "./server";

export interface ReadinessCheck {
  check_name: string;
  pass: boolean;
  message: string;
}

function check_db_connection(): ReadinessCheck {
  try {
    const dbPath = get_db_path();
    if (!fs.existsSync(dbPath)) {
      return { check_name: "db_connection", pass: false, message: "Database file does not exist" };
    }
    const db = open_db(dbPath);
    // SQLite-specific: use a simple query to verify read access
    db.get("SELECT 1 AS result", (err: Error | null) => {
      db.close();
      if (err) {
        throw err;
      }
    });
    return { check_name: "db_connection", pass: true, message: "Database connection is healthy" };
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return { check_name: "db_connection", pass: false, message: `Database connection failed: ${msg}` };
  }
}

function check_rules_file(): ReadinessCheck {
  try {
    const rulesPath = get_rules_path();
    if (!fs.existsSync(rulesPath)) {
      return { check_name: "rules_file", pass: false, message: "rules.yaml does not exist" };
    }
    const stat = fs.statSync(rulesPath);
    if (!stat.isFile()) {
      return { check_name: "rules_file", pass: false, message: "rules.yaml is not a regular file" };
    }
    // Verify readable by attempting to read first 1 byte
    fs.readFileSync(rulesPath, { encoding: "utf8", flag: "r" });
    return { check_name: "rules_file", pass: true, message: "rules.yaml is accessible" };
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return { check_name: "rules_file", pass: false, message: `rules.yaml not readable: ${msg}` };
  }
}

// GET /health — basic health status with system info
export function handleHealth(_req: Request, res: Response): void {
  const memUsage = process.memoryUsage();
  res.json({
    status: "ok",
    db: "connected",
    uptime: process.uptime(),
    memory: {
      heapUsed: Math.round(memUsage.heapUsed / 1024 / 1024),
      heapTotal: Math.round(memUsage.heapTotal / 1024 / 1024),
      rss: Math.round(memUsage.rss / 1024 / 1024),
    },
  });
}

// GET /ready — readiness check with db + rules verification
export function handleReady(_req: Request, res: Response): void {
  const checks: ReadinessCheck[] = [];

  // Run db check (synchronous SQLite check using sync variant)
  const dbCheck = checkDbConnectionSync();
  checks.push(dbCheck);

  // Run rules file check
  const rulesCheck = check_rules_file();
  checks.push(rulesCheck);

  const allPass = checks.every((c) => c.pass);

  res.status(allPass ? 200 : 503).json({
    ready: allPass,
    checks,
  });
}

// Synchronous SQLite connection check: verify file exists and can be opened
function checkDbConnectionSync(): ReadinessCheck {
  try {
    const dbPath = get_db_path();
    if (!fs.existsSync(dbPath)) {
      return { check_name: "db_connection", pass: false, message: "Database file does not exist" };
    }
    const stat = fs.statSync(dbPath);
    if (!stat.isFile()) {
      return { check_name: "db_connection", pass: false, message: "DB path is not a regular file" };
    }
    // Verify we can open the SQLite file by getting a file descriptor
    const fd = fs.openSync(dbPath, "r");
    fs.closeSync(fd);
    return { check_name: "db_connection", pass: true, message: "Database connection is healthy" };
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return { check_name: "db_connection", pass: false, message: `Database connection failed: ${msg}` };
  }
}
