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

if (!existsSync(python)) {
  console.error("Backend venv missing.");
  process.exit(1);
}

const result = spawnSync(python, ["scripts/seed.py"], {
  cwd: backend,
  stdio: "inherit",
  shell: false,
});
process.exit(result.status ?? 1);
