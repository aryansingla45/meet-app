import { Router } from "express";
import { prisma } from "@meet/database";
import { APP_NAME, APP_VERSION, type HealthResponse } from "@meet/shared";
import { env } from "../config/env.js";
import { checkRedis } from "../lib/redis.js";

export const healthRouter = Router();

healthRouter.get("/", async (_req, res) => {
  let database: "up" | "down" = "down";
  let redis: "up" | "down" = "down";

  try {
    await prisma.$queryRaw`SELECT 1`;
    database = "up";
  } catch {
    database = "down";
  }

  try {
    redis = (await checkRedis()) ? "up" : "down";
  } catch {
    redis = "down";
  }

  const allUp = database === "up" && redis === "up";
  const status: HealthResponse["status"] = allUp
    ? "ok"
    : database === "up"
      ? "degraded"
      : "error";

  const body: HealthResponse = {
    status,
    service: APP_NAME,
    version: APP_VERSION,
    timestamp: new Date().toISOString(),
    checks: { database, redis },
  };

  res.status(status === "error" ? 503 : 200).json(body);
});

healthRouter.get("/ready", async (_req, res) => {
  try {
    await prisma.$queryRaw`SELECT 1`;
    res.json({ ready: true, env: env.nodeEnv });
  } catch {
    res.status(503).json({ ready: false });
  }
});
