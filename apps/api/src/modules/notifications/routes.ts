import { Router } from "express";
import { prisma } from "@meet/database";
import { requireAuth } from "../../middleware/auth.js";
import { Redis } from "ioredis";
import { env } from "../../config/env.js";
import { AppError } from "../../middleware/error.js";

export const notificationsRouter = Router();

notificationsRouter.use(requireAuth);

notificationsRouter.get("/", async (req, res, next) => {
  try {
    const unreadOnly = req.query.unread === "true";
    const notifications = await prisma.notification.findMany({
      where: {
        userId: req.user!.id,
        ...(unreadOnly ? { readAt: null } : {}),
      },
      orderBy: { createdAt: "desc" },
      take: 50,
    });
    res.json({ notifications });
  } catch (err) {
    next(err);
  }
});

notificationsRouter.post("/:id/read", async (req, res, next) => {
  try {
    const updated = await prisma.notification.updateMany({
      where: { id: req.params.id, userId: req.user!.id },
      data: { readAt: new Date() },
    });
    if (!updated.count) {
      throw new AppError(404, "not_found", "Notification not found");
    }
    res.json({ ok: true });
  } catch (err) {
    next(err);
  }
});

notificationsRouter.post("/read-all", async (req, res, next) => {
  try {
    await prisma.notification.updateMany({
      where: { userId: req.user!.id, readAt: null },
      data: { readAt: new Date() },
    });
    res.json({ ok: true });
  } catch (err) {
    next(err);
  }
});

notificationsRouter.get("/stream", async (req, res, next) => {
  try {
    const userId = req.user!.id;
    res.setHeader("Content-Type", "text/event-stream");
    res.setHeader("Cache-Control", "no-cache");
    res.setHeader("Connection", "keep-alive");
    res.flushHeaders?.();

    res.write(`event: connected\ndata: ${JSON.stringify({ userId })}\n\n`);

    const subscriber = new Redis(env.redisUrl, {
      maxRetriesPerRequest: null,
      lazyConnect: true,
    });
    await subscriber.connect();
    const channel = `notifications:${userId}`;
    await subscriber.subscribe(channel);

    const onMessage = (_ch: string, message: string) => {
      res.write(`event: notification\ndata: ${message}\n\n`);
    };
    subscriber.on("message", onMessage);

    const heartbeat = setInterval(() => {
      res.write(`: ping\n\n`);
    }, 25_000);

    req.on("close", () => {
      clearInterval(heartbeat);
      subscriber.off("message", onMessage);
      void subscriber.unsubscribe(channel);
      void subscriber.quit();
    });
  } catch (err) {
    next(err);
  }
});
