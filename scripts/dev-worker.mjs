#!/usr/bin/env node
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const backend = resolve(root, "backend");
const isWin = process.platform === "win32";
const arq = isWin
  ? resolve(backend, ".venv/Scripts/arq.exe")
  : resolve(backend, ".venv/bin/arq");

if (!existsSync(arq)) {
  console.error("Backend venv missing. Install backend deps first.");
  process.exit(1);
}

const child = spawn(arq, ["app.workers.sync.WorkerSettings"], {
  cwd: backend,
  stdio: "inherit",
  shell: false,
});
child.on("exit", (code) => process.exit(code ?? 0));
