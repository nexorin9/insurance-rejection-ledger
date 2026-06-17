import request from "supertest";
import app from "../src/api/server";
import fs from "fs";
import path from "path";
import sqlite3 from "sqlite3";
import { RejectionRecord } from "../src/api/db";

const PROJECT_ROOT = path.join(__dirname, "..");
const DB_DIR = path.join(PROJECT_ROOT, "data");
const RULES_PATH = path.join(PROJECT_ROOT, "data", "rules.yaml");

let testCounter = 0;
function makeDbPath(): string {
  return path.join(DB_DIR, `test_${++testCounter}.db`);
}

function ensureDataDir(): void {
  if (!fs.existsSync(DB_DIR)) fs.mkdirSync(DB_DIR, { recursive: true });
}

function loadCsvRecords(): RejectionRecord[] {
  const csvPath = path.join(PROJECT_ROOT, "data", "rejections.csv");
  const content = fs.readFileSync(csvPath, "utf8");
  const lines = content.trim().split("\n");
  const headers = lines[0].split(",");
  const records: RejectionRecord[] = [];
  for (let i = 1; i < lines.length; i++) {
    const values = lines[i].split(",");
    const rec: Record<string, string | number> = {};
    headers.forEach((h, idx) => {
      const val = values[idx] ?? "";
      rec[h.trim()] = isNaN(Number(val)) || val === "" ? val : Number(val);
    });
    records.push({
      date: String(rec.date), dept: String(rec.dept), doctor: String(rec.doctor),
      item_code: String(rec.item_code), item_name: String(rec.item_name),
      quantity: Number(rec.quantity), price: Number(rec.price), amount: Number(rec.amount),
      rejection_code: String(rec.rejection_code), rejection_reason: String(rec.rejection_reason),
      deduction_amount: Number(rec.deduction_amount), mapped_item_name: "", mapped_institution: "",
    });
  }
  return records;
}

// Helper: seed DB using app's own POST /upload endpoint
async function seedViaApi(dbPath: string, records: RejectionRecord[]): Promise<void> {
  process.env.DB_PATH = dbPath;
  await request(app).post("/upload").send({ records }).set("Content-Type", "application/json");
}

// Helper: seed appeal using direct SQLite
async function seedAppeal(dbPath: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const db = new sqlite3.Database(dbPath);
    db.exec(
      `CREATE TABLE IF NOT EXISTS rejections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT, dept TEXT, doctor TEXT, item_code TEXT, item_name TEXT,
        quantity INTEGER, price REAL, amount REAL,
        rejection_code TEXT, rejection_reason TEXT, deduction_amount REAL,
        mapped_item_name TEXT DEFAULT '', mapped_institution TEXT DEFAULT ''
      );
      CREATE TABLE IF NOT EXISTS appeal_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        rejection_id INTEGER, appeal_text TEXT, generated_at TEXT,
        FOREIGN KEY (rejection_id) REFERENCES rejections(id)
      );
      INSERT INTO rejections
        (date, dept, doctor, item_code, item_name, quantity, price, amount,
         rejection_code, rejection_reason, deduction_amount, mapped_item_name, mapped_institution)
        VALUES ('2025-01-05', '心内科', '张华', 'E001', '注射用盐酸胺碘酮', 2, 128.50, 257.00,
                'E001', '限二级以上医院使用', 257.00, '', '');
      INSERT INTO appeal_records (rejection_id, appeal_text, generated_at)
        VALUES (1, '建议补充患者病情说明，证明该药品在本院使用的必要性。', '2025-01-10T10:00:00');`,
      (err: Error | null) => {
        db.close();
        if (err) reject(err);
        else resolve();
      }
    );
  });
}

// ---------------------------------------------------------------------------
// Setup
// ---------------------------------------------------------------------------
beforeAll(() => {
  ensureDataDir();
  process.env.RULES_PATH = RULES_PATH;
  if (!fs.existsSync(RULES_PATH)) fs.writeFileSync(RULES_PATH, "[]");
});

// ---------------------------------------------------------------------------
// POST /upload
// ---------------------------------------------------------------------------
describe("POST /upload", () => {
  it("should return 200 and records_count > 0 when uploading valid CSV records", async () => {
    const dbPath = makeDbPath();
    process.env.DB_PATH = dbPath;
    const records = loadCsvRecords();
    const res = await request(app)
      .post("/upload")
      .send({ records })
      .set("Content-Type", "application/json");

    expect(res.status).toBe(200);
    expect(res.body.records_count).toBeGreaterThan(0);
    expect(res.body.message).toBeDefined();
  });

  it("should return 400 when records is empty array", async () => {
    const dbPath = makeDbPath();
    process.env.DB_PATH = dbPath;
    const res = await request(app)
      .post("/upload")
      .send({ records: [] })
      .set("Content-Type", "application/json");

    expect(res.status).toBe(400);
    expect(res.body.error).toBeDefined();
  });

  it("should return 400 when records field is missing", async () => {
    const dbPath = makeDbPath();
    process.env.DB_PATH = dbPath;
    const res = await request(app)
      .post("/upload")
      .send({})
      .set("Content-Type", "application/json");

    expect(res.status).toBe(400);
    expect(res.body.error).toBeDefined();
  });
});

// ---------------------------------------------------------------------------
// GET /ledger
// ---------------------------------------------------------------------------
describe("GET /ledger", () => {
  it("should return 200 with array body (no filters)", async () => {
    const dbPath = makeDbPath();
    process.env.DB_PATH = dbPath;
    await seedViaApi(dbPath, loadCsvRecords());
    const res = await request(app).get("/ledger");
    expect(res.status).toBe(200);
    expect(Array.isArray(res.body)).toBe(true);
    expect(res.body.length).toBeGreaterThan(0);
  });

  it("should filter by dept query parameter", async () => {
    const dbPath = makeDbPath();
    process.env.DB_PATH = dbPath;
    await seedViaApi(dbPath, loadCsvRecords());
    const res = await request(app).get("/ledger?dept=" + encodeURIComponent("内科"));
    expect(res.status).toBe(200);
    expect(Array.isArray(res.body)).toBe(true);
    for (const record of res.body) {
      expect(record.dept).toMatch(/内科/);
    }
  });

  it("should filter by date_from query parameter", async () => {
    const dbPath = makeDbPath();
    process.env.DB_PATH = dbPath;
    await seedViaApi(dbPath, loadCsvRecords());
    const res = await request(app).get("/ledger?date_from=2025-01-06");
    expect(res.status).toBe(200);
    expect(Array.isArray(res.body)).toBe(true);
    for (const record of res.body) {
      expect(record.date >= "2025-01-06").toBe(true);
    }
  });

  it("should filter by date_to query parameter", async () => {
    const dbPath = makeDbPath();
    process.env.DB_PATH = dbPath;
    await seedViaApi(dbPath, loadCsvRecords());
    const res = await request(app).get("/ledger?date_to=2025-01-06");
    expect(res.status).toBe(200);
    expect(Array.isArray(res.body)).toBe(true);
    for (const record of res.body) {
      expect(record.date <= "2025-01-06").toBe(true);
    }
  });

  it("should return 200 with empty array when no records match filter", async () => {
    const dbPath = makeDbPath();
    process.env.DB_PATH = dbPath;
    await seedViaApi(dbPath, loadCsvRecords());
    const res = await request(app).get("/ledger?dept=" + encodeURIComponent("不存在的科室"));
    expect(res.status).toBe(200);
    expect(Array.isArray(res.body)).toBe(true);
    expect(res.body.length).toBe(0);
  });
});

// ---------------------------------------------------------------------------
// GET /appeal/:id
// ---------------------------------------------------------------------------
describe("GET /appeal/:id", () => {
  it("should return 200 with appeal_text for existing rejection_id", async () => {
    const dbPath = makeDbPath();
    process.env.DB_PATH = dbPath;
    // Must await seeding before making API call
    await seedAppeal(dbPath);
    const res = await request(app).get("/appeal/1");
    expect(res.status).toBe(200);
    expect(res.body.appeal_text).toBe("建议补充患者病情说明，证明该药品在本院使用的必要性。");
    expect(res.body.rejection_id).toBe(1);
  });

  it("should return 404 when appeal does not exist", async () => {
    const dbPath = makeDbPath();
    process.env.DB_PATH = dbPath;
    // Seed only the rejection (no appeal) - must await before API call
    await new Promise<void>((resolve, reject) => {
      const db = new sqlite3.Database(dbPath);
      db.exec(
        `CREATE TABLE IF NOT EXISTS rejections (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          date TEXT, dept TEXT, doctor TEXT, item_code TEXT, item_name TEXT,
          quantity INTEGER, price REAL, amount REAL,
          rejection_code TEXT, rejection_reason TEXT, deduction_amount REAL,
          mapped_item_name TEXT DEFAULT '', mapped_institution TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS appeal_records (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          rejection_id INTEGER, appeal_text TEXT, generated_at TEXT
        );
        INSERT INTO rejections
          (date, dept, doctor, item_code, item_name, quantity, price, amount,
           rejection_code, rejection_reason, deduction_amount, mapped_item_name, mapped_institution)
          VALUES ('2025-01-05', '心内科', '张华', 'E001', '注射用盐酸胺碘酮', 2, 128.50, 257.00,
                  'E001', '限二级以上医院使用', 257.00, '', '');`,
        (err: Error | null) => {
          db.close();
          if (err) reject(err);
          else resolve();
        }
      );
    });
    const res = await request(app).get("/appeal/99999");
    expect(res.status).toBe(404);
    expect(res.body.error).toBe("Appeal not found");
  });

  it("should return 400 when id is not a valid number", async () => {
    const dbPath = makeDbPath();
    process.env.DB_PATH = dbPath;
    const res = await request(app).get("/appeal/abc");
    expect(res.status).toBe(400);
    expect(res.body.error).toBe("Invalid id");
  });
});

// ---------------------------------------------------------------------------
// GET /health
// ---------------------------------------------------------------------------
describe("GET /health", () => {
  it("should return 200 with status ok", async () => {
    const dbPath = makeDbPath();
    process.env.DB_PATH = dbPath;
    const res = await request(app).get("/health");
    expect(res.status).toBe(200);
    expect(res.body.status).toBe("ok");
    expect(res.body.db).toBe("connected");
  });
});

// ---------------------------------------------------------------------------
// GET /rules
// ---------------------------------------------------------------------------
describe("GET /rules", () => {
  it("should return 200 with rules object containing rules array", async () => {
    const res = await request(app).get("/rules");
    expect(res.status).toBe(200);
    expect(res.body).toBeDefined();
    expect(typeof res.body).toBe("object");
    expect(Array.isArray(res.body.rules)).toBe(true);
  });
});
