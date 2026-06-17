import sqlite3 from "sqlite3";

export interface RejectionRecord {
  id?: number;
  date: string;
  dept: string;
  doctor: string;
  item_code: string;
  item_name: string;
  quantity: number;
  price: number;
  amount: number;
  rejection_code: string;
  rejection_reason: string;
  deduction_amount: number;
  mapped_item_name: string;
  mapped_institution: string;
}

export interface AppealRecord {
  id?: number;
  rejection_id: number;
  appeal_text: string;
  generated_at: string;
}

export function open_db(db_path: string): sqlite3.Database {
  return new sqlite3.Database(db_path);
}

export function init_db_sync(db_path: string): void {
  const db = open_db(db_path);
  db.serialize(() => {
    db.run(`
      CREATE TABLE IF NOT EXISTS rejections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT,
        dept TEXT,
        doctor TEXT,
        item_code TEXT,
        item_name TEXT,
        quantity INTEGER,
        price REAL,
        amount REAL,
        rejection_code TEXT,
        rejection_reason TEXT,
        deduction_amount REAL,
        mapped_item_name TEXT DEFAULT '',
        mapped_institution TEXT DEFAULT ''
      )
    `);
    db.run(`
      CREATE TABLE IF NOT EXISTS rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE,
        type TEXT,
        condition TEXT,
        action TEXT,
        rule_text TEXT,
        source TEXT
      )
    `);
    db.run(`
      CREATE TABLE IF NOT EXISTS appeal_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        rejection_id INTEGER,
        appeal_text TEXT,
        generated_at TEXT,
        FOREIGN KEY (rejection_id) REFERENCES rejections(id)
      )
    `);
  });
  db.close();
}

export function insert_rejections_sync(db: sqlite3.Database, records: RejectionRecord[]): number {
  let count = 0;
  db.serialize(() => {
    const stmt = db.prepare(`
      INSERT INTO rejections
      (date, dept, doctor, item_code, item_name, quantity, price, amount,
       rejection_code, rejection_reason, deduction_amount, mapped_item_name, mapped_institution)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `);
    for (const r of records) {
      stmt.run([
        r.date, r.dept, r.doctor, r.item_code, r.item_name, r.quantity, r.price, r.amount,
        r.rejection_code, r.rejection_reason, r.deduction_amount, r.mapped_item_name, r.mapped_institution,
      ]);
      count++;
    }
    stmt.finalize();
  });
  return count;
}

export function get_all_rejections_sync(db: sqlite3.Database): Promise<RejectionRecord[]> {
  return new Promise((resolve, reject) => {
    db.all("SELECT * FROM rejections", (err, rows) => {
      if (err) reject(err);
      else resolve(rows as RejectionRecord[]);
    });
  });
}

export function get_rejection_by_id_sync(db: sqlite3.Database, id: number): Promise<RejectionRecord | undefined> {
  return new Promise((resolve, reject) => {
    db.get("SELECT * FROM rejections WHERE id = ?", id, (err, row) => {
      if (err) reject(err);
      else resolve(row as RejectionRecord | undefined);
    });
  });
}

export function get_appeal_by_rejection_id_sync(db: sqlite3.Database, rejection_id: number): Promise<AppealRecord | undefined> {
  return new Promise((resolve, reject) => {
    db.get("SELECT * FROM appeal_records WHERE rejection_id = ?", rejection_id, (err, row) => {
      if (err) reject(err);
      else resolve(row as AppealRecord | undefined);
    });
  });
}

export function close_db(db: sqlite3.Database): void {
  db.close();
}