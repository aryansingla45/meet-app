import { Router } from "express";
import { z } from "zod";
import { prisma } from "@meet/database";
import { requireAuth } from "../../middleware/auth.js";
import { validateBody } from "../../middleware/error.js";

export const usersRouter = Router();

usersRouter.use(requireAuth);

const updateUserSchema = z.object({
  name: z.string().min(1).max(200).optional(),
  timezone: z.string().min(1).max(100).optional(),
  workHoursStart: z.string().regex(/^\d{2}:\d{2}$/).optional(),
  workHoursEnd: z.string().regex(/^\d{2}:\d{2}$/).optional(),
});

const updatePrefsSchema = z.object({
  minMeetingGapMinutes: z.number().int().min(0).max(120).optional(),
  maxMeetingsPerDay: z.number().int().min(1).max(20).optional(),
  preferredMeetingDuration: z.number().int().min(15).max(240).optional(),
  noMeetingAfterTime: z.string().regex(/^\d{2}:\d{2}$/).optional(),
  lunchTimeStart: z.string().regex(/^\d{2}:\d{2}$/).optional(),
  lunchTimeEnd: z.string().regex(/^\d{2}:\d{2}$/).optional(),
  focusBlocksEnabled: z.boolean().optional(),
});

usersRouter.patch("/me", validateBody(updateUserSchema), async (req, res, next) => {
  try {
    const user = await prisma.user.update({
      where: { id: req.user!.id },
      data: req.body,
    });
    res.json({
      user: {
        id: user.id,
        email: user.email,
        name: user.name,
        timezone: user.timezone,
        workHoursStart: user.workHoursStart,
        workHoursEnd: user.workHoursEnd,
      },
    });
  } catch (err) {
    next(err);
  }
});

usersRouter.patch(
  "/me/preferences",
  validateBody(updatePrefsSchema),
  async (req, res, next) => {
    try {
      const prefs = await prisma.schedulingPreferences.upsert({
        where: { userId: req.user!.id },
        update: req.body,
        create: { userId: req.user!.id, ...req.body },
      });
      res.json({ preferences: prefs });
    } catch (err) {
      next(err);
    }
  },
);
