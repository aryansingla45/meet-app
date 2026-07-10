#!/usr/bin/env node
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const backend = resolve(root, "backend");
const isWin = process.platform === "win32";
const python = isWin
  ? resolve(backend, ".venv/Scripts/python.exe")
  : resolve(backend, ".venv/bin/python");
const uvicorn = isWin
  ? resolve(backend, ".venv/Scripts/uvicorn.exe")
  : resolve(backend, ".venv/bin/uvicorn");

if (!existsSync(python)) {
  console.error("Backend venv missing. Run: cd backend && python -m venv .venv && pip install -e \".[dev]\"");
  process.exit(1);
}

const child = spawn(
  uvicorn,
  ["app.main:app", "--reload", "--host", "0.0.0.0", "--port", "3001"],
  { cwd: backend, stdio: "inherit", shell: false },
);
child.on("exit", (code) => process.exit(code ?? 0));
