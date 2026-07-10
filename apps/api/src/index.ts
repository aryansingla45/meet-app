import cors from "cors";
import cookieParser from "cookie-parser";
import express from "express";
import helmet from "helmet";
import { pinoHttp } from "pino-http";
import { assertEnv, env } from "./config/env.js";
import { errorHandler, notFoundHandler } from "./middleware/error.js";
import { apiRouter } from "./routes/index.js";
import { disconnectRedis } from "./lib/redis.js";
import { prisma } from "@meet/database";
import { startSyncWorker } from "./jobs/sync-queue.js";
import { logger } from "./lib/logger.js";

assertEnv();

const app = express();

app.use(helmet({ contentSecurityPolicy: false }));
app.use(
  cors({
    origin: (origin, callback) => {
      if (!origin) {
        callback(null, true);
        return;
      }
      const allowed = new Set([
        env.webUrl,
        "http://localhost:8081",
        "http://127.0.0.1:8081",
        "http://localhost:19006",
      ]);
      if (allowed.has(origin) || env.nodeEnv !== "production") {
        callback(null, true);
        return;
      }
      callback(new Error("Not allowed by CORS"));
    },
    credentials: true,
  }),
);
app.use(express.json({ limit: "2mb" }));
app.use(express.urlencoded({ extended: true }));
app.use(cookieParser());
app.use(
  pinoHttp({
    logger,
    autoLogging: env.nodeEnv !== "test",
  }),
);

app.get("/", (_req, res) => {
  res.redirect("/api/v1/health");
});

app.use("/api/v1", apiRouter);

app.use(notFoundHandler);
app.use(errorHandler);

const server = app.listen(env.port, () => {
  logger.info(`Meet API listening on ${env.apiUrl} (port ${env.port})`);
  if (env.runWorkers) {
    startSyncWorker();
  } else {
    logger.info("RUN_WORKERS=false — sync worker not started in API process");
  }
});

async function shutdown(signal: string) {
  logger.info({ signal }, "Shutting down");
  server.close(async () => {
    await prisma.$disconnect();
    await disconnectRedis();
    process.exit(0);
  });
}

process.on("SIGINT", () => void shutdown("SIGINT"));
process.on("SIGTERM", () => void shutdown("SIGTERM"));
