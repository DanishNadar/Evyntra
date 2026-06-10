import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

export function ensureParentDir(filePath: string) {
  const parentDir = path.dirname(filePath);
  fs.mkdirSync(parentDir, { recursive: true });
}

export function openSqliteDb(dbPath: string) {
  ensureParentDir(dbPath);
  return new DatabaseSync(dbPath);
}

export function runSqlFile(db: DatabaseSync, sqlPath: string) {
  const sql = fs.readFileSync(sqlPath, "utf8");
  db.exec(sql);
}

export function parseArgs(argv: string[]) {
  const args: Record<string, string | boolean> = {};
  for (let index = 0; index < argv.length; index += 1) {
    const item = argv[index];
    if (!item.startsWith("--")) continue;
    const key = item.slice(2);
    const next = argv[index + 1];
    if (!next || next.startsWith("--")) {
      args[key] = true;
    } else {
      args[key] = next;
      index += 1;
    }
  }
  return args;
}
