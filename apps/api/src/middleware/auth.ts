import type { NextFunction, Request, Response } from "express";
import { prisma, type User } from "@meet/database";
import { AppError } from "./error.js";
import {
  ACCESS_COOKIE,
  verifyAccessToken,
} from "../lib/jwt.js";

export type AuthedRequest = Request & {
  user: User;
};

declare global {
  namespace Express {
    interface Request {
      user?: User;
    }
  }
}

export async function requireAuth(
  req: Request,
  _res: Response,
  next: NextFunction,
) {
  try {
    const header = req.headers.authorization;
    const bearer = header?.startsWith("Bearer ")
      ? header.slice(7)
      : undefined;
    const token = bearer ?? req.cookies?.[ACCESS_COOKIE];

    if (!token) {
      throw new AppError(401, "unauthorized", "Authentication required");
    }

    const payload = verifyAccessToken(token);
    const user = await prisma.user.findUnique({ where: { id: payload.sub } });
    if (!user) {
      throw new AppError(401, "unauthorized", "User not found");
    }

    req.user = user;
    next();
  } catch (err) {
    if (err instanceof AppError) {
      next(err);
      return;
    }
    next(new AppError(401, "unauthorized", "Invalid or expired token"));
  }
}

export function optionalAuth(
  req: Request,
  res: Response,
  next: NextFunction,
) {
  const header = req.headers.authorization;
  const bearer = header?.startsWith("Bearer ")
    ? header.slice(7)
    : undefined;
  const token = bearer ?? req.cookies?.[ACCESS_COOKIE];
  if (!token) {
    next();
    return;
  }
  void requireAuth(req, res, next);
}
