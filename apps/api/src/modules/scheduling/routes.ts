import { Router } from "express";
import { prisma } from "@meet/database";
import {
  parseRequestSchema,
  proposeTimesSchema,
} from "@meet/shared";
import { requireAuth } from "../../middleware/auth.js";
import { validateBody } from "../../middleware/error.js";
import { idempotency } from "../../middleware/rate-limit.js";
import { parseSchedulingRequest } from "./nlu.js";
import { proposeTimes } from "./propose.js";
import { findConflictsForUser } from "./conflicts.js";
import { createEvent } from "../events/service.js";

export const schedulingRouter = Router();

schedulingRouter.use(requireAuth);
schedulingRouter.use(idempotency());

schedulingRouter.post(
  "/parse-request",
  validateBody(parseRequestSchema),
  async (req, res, next) => {
    const started = Date.now();
    try {
      const timezone =
        req.body.timezone ?? req.user!.timezone ?? "UTC";
      const intent = await parseSchedulingRequest(req.body.text, timezone);

      const meetingRequest = await prisma.meetingRequest.create({
        data: {
          userId: req.user!.id,
          requestText: req.body.text,
          requestType: intent.intent,
          parsedIntent: intent,
          status: "parsed",
          processingTimeMs: Date.now() - started,
        },
      });

      let proposals: Awaited<ReturnType<typeof proposeTimes>> = [];
      let conflicts: Awaited<ReturnType<typeof findConflictsForUser>> = [];

      if (
        (intent.intent === "schedule" || intent.intent === "focus_block") &&
        intent.startTime &&
        intent.endTime
      ) {
        conflicts = await findConflictsForUser(
          req.user!.id,
          new Date(intent.startTime),
          new Date(intent.endTime),
        );
      }

      if (
        (intent.intent === "schedule" || intent.intent === "focus_block") &&
        (!intent.startTime || conflicts.length > 0)
      ) {
        proposals = await proposeTimes(req.user!.id, {
          durationMinutes: intent.durationMinutes ?? 30,
          count: 3,
        });
      }

      res.json({
        meetingRequestId: meetingRequest.id,
        intent,
        conflicts,
        proposals,
      });
    } catch (err) {
      next(err);
    }
  },
);

schedulingRouter.post(
  "/propose-times",
  validateBody(proposeTimesSchema),
  async (req, res, next) => {
    try {
      const slots = await proposeTimes(req.user!.id, {
        durationMinutes: req.body.durationMinutes,
        earliestStart: req.body.earliestStart
          ? new Date(req.body.earliestStart)
          : undefined,
        latestEnd: req.body.latestEnd
          ? new Date(req.body.latestEnd)
          : undefined,
        count: req.body.count,
      });
      res.json({ slots });
    } catch (err) {
      next(err);
    }
  },
);

schedulingRouter.get("/availability", async (req, res, next) => {
  try {
    const from = req.query.from
      ? new Date(String(req.query.from))
      : new Date();
    const to = req.query.to
      ? new Date(String(req.query.to))
      : new Date(Date.now() + 7 * 24 * 60 * 60 * 1000);

    const events = await prisma.event.findMany({
      where: {
        calendar: { userId: req.user!.id },
        startTime: { lt: to },
        endTime: { gt: from },
      },
      orderBy: { startTime: "asc" },
      select: {
        id: true,
        title: true,
        startTime: true,
        endTime: true,
        isFocusBlock: true,
      },
    });

    res.json({ from, to, busy: events });
  } catch (err) {
    next(err);
  }
});

schedulingRouter.post("/confirm", async (req, res, next) => {
  try {
    const {
      meetingRequestId,
      title,
      startTime,
      endTime,
      attendees = [],
      isFocusBlock = false,
    } = req.body as {
      meetingRequestId?: string;
      title: string;
      startTime: string;
      endTime: string;
      attendees?: string[];
      isFocusBlock?: boolean;
    };

    const result = await createEvent(req.user!.id, {
      title,
      startTime,
      endTime,
      isFocusBlock,
      attendees: attendees.map((email) => ({
        email: email.includes("@") ? email : `${email.replace(/\s+/g, ".").toLowerCase()}@example.com`,
      })),
    });

    if (meetingRequestId) {
      await prisma.meetingRequest.update({
        where: { id: meetingRequestId },
        data: {
          status: "completed",
          createdEventId: result.event.id,
        },
      });
    }

    // mark createdByAi
    await prisma.event.update({
      where: { id: result.event.id },
      data: { createdByAi: true },
    });

    res.status(201).json(result);
  } catch (err) {
    next(err);
  }
});
