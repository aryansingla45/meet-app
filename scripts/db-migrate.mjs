#!/usr/bin/env node
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const backend = resolve(root, "backend");
const isWin = process.platform === "win32";
const python = isWin
  ? resolve(backend, ".venv/Scripts/python.exe")
  : resolve(backend, ".venv/bin/python");
const alembic = isWin
  ? resolve(backend, ".venv/Scripts/alembic.exe")
  : resolve(backend, ".venv/bin/alembic");

if (!existsSync(python) || !existsSync(alembic)) {
  console.error("Backend venv missing. Run: cd backend && python -m venv .venv && pip install -e \".[dev]\"");
  process.exit(1);
}

let result = spawnSync(python, ["scripts/ensure_schema.py"], {
  cwd: backend,
  stdio: "inherit",
  shell: false,
});
if (result.status !== 0) process.exit(result.status ?? 1);

result = spawnSync(alembic, ["upgrade", "head"], {
  cwd: backend,
  stdio: "inherit",
  shell: false,
});
process.exit(result.status ?? 1);
