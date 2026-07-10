import type { NextFunction, Request, Response } from "express";
import rateLimit from "express-rate-limit";
import { prisma } from "@meet/database";

export const apiRateLimiter = rateLimit({
  windowMs: 60_000,
  max: 120,
  standardHeaders: true,
  legacyHeaders: false,
  message: {
    error: "rate_limited",
    message: "Too many requests, try again shortly",
  },
});

export const authRateLimiter = rateLimit({
  windowMs: 60_000,
  max: 30,
  standardHeaders: true,
  legacyHeaders: false,
});

export function idempotency() {
  return async (req: Request, res: Response, next: NextFunction) => {
    if (!["POST", "PATCH", "PUT"].includes(req.method)) {
      next();
      return;
    }

    const key = req.header("idempotency-key");
    if (!key || !req.user) {
      next();
      return;
    }

    const existing = await prisma.idempotencyKey.findUnique({
      where: {
        userId_key: { userId: req.user.id, key },
      },
    });

    if (existing) {
      if (existing.method === req.method && existing.path === req.originalUrl) {
        res.status(existing.statusCode).json(existing.responseJson);
        return;
      }
      // Same key used for a different endpoint — reject to avoid cross-route replay
      res.status(409).json({
        error: "idempotency_conflict",
        message: "Idempotency-Key was already used for a different request",
      });
      return;
    }

    const originalJson = res.json.bind(res);
    res.json = ((body: unknown) => {
      void prisma.idempotencyKey
        .create({
          data: {
            userId: req.user!.id,
            key,
            method: req.method,
            path: req.originalUrl,
            statusCode: res.statusCode || 200,
            responseJson: body as object,
          },
        })
        .catch(() => undefined);
      return originalJson(body);
    }) as typeof res.json;

    next();
  };
}
