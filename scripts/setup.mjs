#!/usr/bin/env node
import { spawnSync } from "node:child_process";
import { copyFileSync, existsSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const backend = resolve(root, "backend");
const isWin = process.platform === "win32";

function run(command, args, options = {}) {
  console.log(`\n> ${command} ${args.join(" ")}`);
  const result = spawnSync(command, args, {
    cwd: options.cwd ?? root,
    stdio: "inherit",
    shell: true,
    ...options,
  });
  if (result.status !== 0) {
    process.exit(result.status ?? 1);
  }
}

console.log("Meet setup — FastAPI backend + React web");

if (!existsSync(resolve(root, ".env"))) {
  copyFileSync(resolve(root, ".env.example"), resolve(root, ".env"));
  console.log("Created .env from .env.example");
} else {
  console.log(".env already exists");
}

run("pnpm", ["install"]);

const venvPython = isWin
  ? resolve(backend, ".venv/Scripts/python.exe")
  : resolve(backend, ".venv/bin/python");

if (!existsSync(venvPython)) {
  run("python", ["-m", "venv", ".venv"], { cwd: backend });
}
run(venvPython, ["-m", "pip", "install", "-U", "pip"], { cwd: backend, shell: false });
run(venvPython, ["-m", "pip", "install", "-e", ".[dev]"], { cwd: backend, shell: false });

run("docker", ["compose", "up", "-d"]);

console.log("\nWaiting for Postgres to be healthy...");
run("docker", [
  "compose",
  "exec",
  "-T",
  "postgres",
  "pg_isready",
  "-U",
  "meet",
  "-d",
  "meet_app",
]);

const alembic = isWin
  ? resolve(backend, ".venv/Scripts/alembic.exe")
  : resolve(backend, ".venv/bin/alembic");
run(alembic, ["upgrade", "head"], { cwd: backend, shell: false });
run(venvPython, ["scripts/seed.py"], { cwd: backend, shell: false });

console.log(`
Setup complete.

Next:
  pnpm dev:api      # FastAPI :3001
  pnpm dev:web      # React :5173
  pnpm dev:worker   # arq calendar sync worker

Health check:
  curl http://localhost:3001/api/v1/health
`);
