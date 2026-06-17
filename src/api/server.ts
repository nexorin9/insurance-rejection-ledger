import express, { Express, Request, Response } from "express";
import cors from "cors";
import path from "path";
import fs from "fs";
import { open_db, init_db_sync, insert_rejections_sync, get_all_rejections_sync, get_rejection_by_id_sync, get_appeal_by_rejection_id_sync, close_db, RejectionRecord } from "./db";
import { requestLogger, notFoundHandler, dbErrorHandler, errorMiddleware } from "./error_handler";
import { handleHealth, handleReady } from "./health";

export function get_db_path(): string {
  return process.env.DB_PATH || path.join(__dirname, "../../data/ledger.db");
}

export function get_rules_path(): string {
  return process.env.RULES_PATH || path.join(__dirname, "../../data/rules.yaml");
}

function create_app(): Express {
  const app: Express = express();
  app.use(cors());
  app.use(express.json({ limit: "10mb" }));
  app.use(requestLogger);

  // POST /upload — upload rejection records, write to SQLite
  app.post("/upload", (req: Request, res: Response) => {
    try {
      const { records } = req.body as { records?: RejectionRecord[] };
      if (!Array.isArray(records) || records.length === 0) {
        res.status(400).json({ error: "records is required and must be non-empty array" });
        return;
      }

      const dbPath = get_db_path();
      init_db_sync(dbPath);
      const db = open_db(dbPath);
      const count = insert_rejections_sync(db, records);
      close_db(db);

      res.json({ records_count: count, message: `Successfully imported ${count} rejection records` });
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      res.status(500).json({ error: "Upload failed", details: msg });
    }
  });

  // GET /ledger — query ledger with optional filters
  app.get("/ledger", async (req: Request, res: Response) => {
    try {
      const dbPath = get_db_path();
      if (!fs.existsSync(dbPath)) {
        res.json([]);
        return;
      }
      const db = open_db(dbPath);
      const records = await get_all_rejections_sync(db);

      const { date_from, date_to, dept, classification } = req.query;
      let filtered = [...records];
      if (date_from) {
        filtered = filtered.filter((r) => r.date >= date_from);
      }
      if (date_to) {
        filtered = filtered.filter((r) => r.date <= date_to);
      }
      if (dept) {
        filtered = filtered.filter((r) => r.dept === dept);
      }
      if (classification) {
        filtered = filtered.filter((r) => (r as unknown as Record<string, unknown>).classification === classification);
      }

      close_db(db);
      res.json(filtered);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      res.status(500).json({ error: "Query failed", details: msg });
    }
  });

  // GET /appeal/:id — get appeal by rejection_id
  app.get("/appeal/:id", async (req: Request, res: Response) => {
    try {
      const id = parseInt(req.params.id, 10);
      if (isNaN(id)) {
        res.status(400).json({ error: "Invalid id" });
        return;
      }

      const dbPath = get_db_path();
      if (!fs.existsSync(dbPath)) {
        res.status(404).json({ error: "Appeal not found" });
        return;
      }
      const db = open_db(dbPath);
      const appeal = await get_appeal_by_rejection_id_sync(db, id);
      close_db(db);

      if (!appeal) {
        res.status(404).json({ error: "Appeal not found" });
        return;
      }

      res.json(appeal);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      res.status(500).json({ error: "Query failed", details: msg });
    }
  });

  // GET /rules — return loaded rules list
  app.get("/rules", (_req: Request, res: Response) => {
    try {
      const rulesPath = get_rules_path();
      if (!fs.existsSync(rulesPath)) {
        res.status(404).json({ error: "Rules file not found" });
        return;
      }
      // Dynamically parse YAML to return rules list
      const yaml = require("js-yaml");
      const rulesData = yaml.load(fs.readFileSync(rulesPath, "utf8")) as unknown[];
      res.json(rulesData);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      res.status(500).json({ error: "Failed to load rules", details: msg });
    }
  });

  // GET /health — basic health check
  app.get("/health", handleHealth);

  // GET /ready — readiness check
  app.get("/ready", handleReady);

  // 404 catch-all (must be last route)
  app.use(notFoundHandler);

  // Global error handler
  app.use(dbErrorHandler);
  app.use(errorMiddleware);

  return app;
}

const app = create_app();
const PORT = process.env.PORT || 3000;

if (require.main === module) {
  app.listen(PORT, () => {
    console.log(`Insurance Rejection Ledger API running on port ${PORT}`);
  });
}

export default app;