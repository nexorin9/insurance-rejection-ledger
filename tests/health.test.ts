import request from "supertest";
import app from "../src/api/server";
import fs from "fs";
import path from "path";

// Compute paths relative to project root (where the app's __dirname resolves to)
const PROJECT_ROOT = path.join(__dirname, "..");
const DB_PATH = path.join(PROJECT_ROOT, "data", "ledger.db");
const RULES_PATH = path.join(PROJECT_ROOT, "data", "rules.yaml");

describe("GET /health", () => {
  it("should return 200 with status ok and system info", async () => {
    const res = await request(app).get("/health");
    expect(res.status).toBe(200);
    expect(res.body.status).toBe("ok");
    expect(res.body.db).toBe("connected");
    expect(typeof res.body.uptime).toBe("number");
    expect(res.body.memory).toBeDefined();
    expect(typeof res.body.memory.heapUsed).toBe("number");
    expect(typeof res.body.memory.heapTotal).toBe("number");
    expect(typeof res.body.memory.rss).toBe("number");
  });
});

describe("GET /ready", () => {
  beforeAll(() => {
    // Ensure data directory exists
    const dataDir = path.join(PROJECT_ROOT, "data");
    if (!fs.existsSync(dataDir)) {
      fs.mkdirSync(dataDir, { recursive: true });
    }
    // Align env vars so the app uses the same paths as the test
    process.env.DB_PATH = DB_PATH;
    process.env.RULES_PATH = RULES_PATH;
  });

  it("should return 503 when db does not exist", async () => {
    const dbExists = fs.existsSync(DB_PATH);
    const backupPath = dbExists ? DB_PATH + ".bak" : null;
    if (dbExists) {
      fs.renameSync(DB_PATH, backupPath!);
    }
    try {
      const res = await request(app).get("/ready");
      expect(res.status).toBe(503);
      expect(res.body.ready).toBe(false);
      expect(Array.isArray(res.body.checks)).toBe(true);
      const dbCheck = res.body.checks.find(
        (c: { check_name: string }) => c.check_name === "db_connection"
      );
      expect(dbCheck.pass).toBe(false);
    } finally {
      if (dbExists && backupPath) {
        fs.renameSync(backupPath, DB_PATH);
      }
    }
  });

  it("should return 503 when rules.yaml does not exist", async () => {
    const rulesExists = fs.existsSync(RULES_PATH);
    const backupPath = rulesExists ? RULES_PATH + ".bak" : null;
    if (rulesExists) {
      fs.renameSync(RULES_PATH, backupPath!);
    }
    try {
      const res = await request(app).get("/ready");
      expect(res.status).toBe(503);
      expect(res.body.ready).toBe(false);
      const rulesCheck = res.body.checks.find(
        (c: { check_name: string }) => c.check_name === "rules_file"
      );
      expect(rulesCheck.pass).toBe(false);
    } finally {
      if (rulesExists && backupPath) {
        fs.renameSync(backupPath, RULES_PATH);
      }
    }
  });

  it("should return 200 when db and rules.yaml both exist", async () => {
    // Create placeholder files so the app can open them
    const dataDir = path.join(PROJECT_ROOT, "data");
    if (!fs.existsSync(dataDir)) {
      fs.mkdirSync(dataDir, { recursive: true });
    }
    if (!fs.existsSync(DB_PATH)) {
      // Touch the file so it exists (app will validate it opens)
      fs.closeSync(fs.openSync(DB_PATH, "w"));
    }
    if (!fs.existsSync(RULES_PATH)) {
      fs.writeFileSync(RULES_PATH, "# placeholder rules file\n");
    }
    const res = await request(app).get("/ready");
    expect(res.status).toBe(200);
    expect(res.body.ready).toBe(true);
    expect(Array.isArray(res.body.checks)).toBe(true);
    expect(res.body.checks.length).toBeGreaterThanOrEqual(2);
    res.body.checks.forEach((c: { check_name: string; pass: boolean; message: string }) => {
      expect(typeof c.check_name).toBe("string");
      expect(typeof c.pass).toBe("boolean");
      expect(typeof c.message).toBe("string");
    });
    const allPass = res.body.checks.every((c: { pass: boolean }) => c.pass);
    if (allPass) {
      expect(res.body.ready).toBe(true);
    }
  });
});
