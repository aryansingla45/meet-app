import { Router } from "express";
import {
  anthropicConfigured,
  env,
  elevenLabsConfigured,
  googleConfigured,
  microsoftConfigured,
  openaiConfigured,
  slackConfigured,
} from "../../config/env.js";
import { AppError } from "../../middleware/error.js";
import { requireAuth } from "../../middleware/auth.js";
import {
  ACCESS_COOKIE,
  REFRESH_COOKIE,
  cookieOptions,
  signAccessToken,
  signRefreshToken,
  verifyRefreshToken,
} from "../../lib/jwt.js";
import { getGoogleAuthUrl } from "./google.js";
import { getMicrosoftAuthUrl } from "./microsoft.js";
import { ensureDevUser, upsertUserFromGoogle } from "./service.js";
import { upsertUserFromMicrosoft } from "../calendars/outlook-sync.js";
import { prisma } from "@meet/database";
import { enqueueCalendarSync } from "../../jobs/sync-queue.js";
import { authRateLimiter } from "../../middleware/rate-limit.js";

export const authRouter = Router();

function setAuthCookies(
  res: import("express").Response,
  userId: string,
  email: string,
) {
  const access = signAccessToken(userId, email);
  const refresh = signRefreshToken(userId);
  res.cookie(ACCESS_COOKIE, access, {
    ...cookieOptions,
    maxAge: 15 * 60 * 1000,
  });
  res.cookie(REFRESH_COOKIE, refresh, {
    ...cookieOptions,
    maxAge: 30 * 24 * 60 * 60 * 1000,
  });
  return { access, refresh };
}

authRouter.use(authRateLimiter);

authRouter.get("/status", (_req, res) => {
  res.json({
    googleConfigured: googleConfigured(),
    microsoftConfigured: microsoftConfigured(),
    anthropicConfigured: anthropicConfigured(),
    openaiConfigured: openaiConfigured(),
    elevenLabsConfigured: elevenLabsConfigured(),
    slackConfigured: slackConfigured(),
    devLoginEnabled: env.nodeEnv !== "production",
  });
});

authRouter.get("/google", (_req, res) => {
  if (!googleConfigured()) {
    throw new AppError(
      503,
      "google_not_configured",
      "Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env",
    );
  }
  const url = getGoogleAuthUrl("login");
  res.redirect(url);
});

authRouter.get("/google/callback", async (req, res, next) => {
  try {
    const code = req.query.code;
    if (typeof code !== "string") {
      throw new AppError(400, "bad_request", "Missing OAuth code");
    }
    const user = await upsertUserFromGoogle(code);
    setAuthCookies(res, user.id, user.email);

    const calendar = await prisma.calendar.findFirst({
      where: { userId: user.id, provider: "google", isPrimary: true },
    });
    if (calendar) {
      await enqueueCalendarSync(calendar.id);
    }

    res.redirect(`${env.webUrl}/calendar`);
  } catch (err) {
    next(err);
  }
});

authRouter.get("/microsoft", (_req, res) => {
  const url = getMicrosoftAuthUrl("login");
  res.redirect(url);
});

authRouter.get("/microsoft/callback", async (req, res, next) => {
  try {
    const code = req.query.code;
    if (typeof code !== "string") {
      throw new AppError(400, "bad_request", "Missing OAuth code");
    }
    const user = await upsertUserFromMicrosoft(code);
    setAuthCookies(res, user.id, user.email);

    const calendar = await prisma.calendar.findFirst({
      where: { userId: user.id, provider: "outlook", isPrimary: true },
    });
    if (calendar) {
      await enqueueCalendarSync(calendar.id);
    }

    res.redirect(`${env.webUrl}/calendar`);
  } catch (err) {
    next(err);
  }
});

authRouter.post("/dev-login", async (_req, res, next) => {
  try {
    if (env.nodeEnv === "production") {
      throw new AppError(404, "not_found", "Not available");
    }
    const user = await ensureDevUser();
    const tokens = setAuthCookies(res, user.id, user.email);
    res.json({
      user: {
        id: user.id,
        email: user.email,
        name: user.name,
        timezone: user.timezone,
      },
      accessToken: tokens.access,
    });
  } catch (err) {
    next(err);
  }
});

authRouter.post("/refresh", async (req, res, next) => {
  try {
    const token = req.cookies?.[REFRESH_COOKIE];
    if (!token) {
      throw new AppError(401, "unauthorized", "No refresh token");
    }
    const payload = verifyRefreshToken(token);
    const user = await prisma.user.findUnique({ where: { id: payload.sub } });
    if (!user) {
      throw new AppError(401, "unauthorized", "User not found");
    }
    const tokens = setAuthCookies(res, user.id, user.email);
    res.json({ ok: true, accessToken: tokens.access });
  } catch (err) {
    next(err);
  }
});

authRouter.post("/logout", (_req, res) => {
  res.clearCookie(ACCESS_COOKIE, cookieOptions);
  res.clearCookie(REFRESH_COOKIE, cookieOptions);
  res.json({ ok: true });
});

authRouter.get("/me", requireAuth, async (req, res) => {
  const user = req.user!;
  const calendars = await prisma.calendar.findMany({
    where: { userId: user.id },
    select: {
      id: true,
      provider: true,
      name: true,
      isPrimary: true,
      lastSyncedAt: true,
      syncEnabled: true,
    },
  });
  const prefs = await prisma.schedulingPreferences.findUnique({
    where: { userId: user.id },
  });

  res.json({
    user: {
      id: user.id,
      email: user.email,
      name: user.name,
      timezone: user.timezone,
      workHoursStart: user.workHoursStart,
      workHoursEnd: user.workHoursEnd,
      avatarUrl: user.avatarUrl,
    },
    calendars,
    preferences: prefs,
  });
});
