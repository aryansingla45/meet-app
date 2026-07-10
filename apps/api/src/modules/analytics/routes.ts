import { Router } from "express";
import {
  addDays,
  differenceInMinutes,
  endOfWeek,
  startOfWeek,
  format,
} from "date-fns";
import { prisma } from "@meet/database";
import { requireAuth } from "../../middleware/auth.js";

export const analyticsRouter = Router();

analyticsRouter.use(requireAuth);

analyticsRouter.get("/weekly", async (req, res, next) => {
  try {
    const anchor = req.query.week
      ? new Date(String(req.query.week))
      : new Date();
    const from = startOfWeek(anchor, { weekStartsOn: 1 });
    const to = endOfWeek(anchor, { weekStartsOn: 1 });
    const prevFrom = addDays(from, -7);
    const prevTo = addDays(to, -7);

    const [events, prevEvents] = await Promise.all([
      prisma.event.findMany({
        where: {
          calendar: { userId: req.user!.id },
          startTime: { gte: from, lte: to },
        },
      }),
      prisma.event.findMany({
        where: {
          calendar: { userId: req.user!.id },
          startTime: { gte: prevFrom, lte: prevTo },
        },
      }),
    ]);

    const summarize = (list: typeof events) => {
      let meetingMinutes = 0;
      let focusMinutes = 0;
      const byDay: Record<string, number> = {};
      const byType = { meetings: 0, focus: 0, aiCreated: 0 };

      for (const e of list) {
        const mins = Math.max(
          0,
          differenceInMinutes(e.endTime, e.startTime),
        );
        const day = format(e.startTime, "EEE");
        byDay[day] = (byDay[day] ?? 0) + mins / 60;
        if (e.isFocusBlock) {
          focusMinutes += mins;
          byType.focus += 1;
        } else {
          meetingMinutes += mins;
          byType.meetings += 1;
        }
        if (e.createdByAi) byType.aiCreated += 1;
      }

      return {
        meetingHours: Math.round((meetingMinutes / 60) * 10) / 10,
        focusHours: Math.round((focusMinutes / 60) * 10) / 10,
        eventCount: list.length,
        byDay,
        byType,
      };
    };

    const current = summarize(events);
    const previous = summarize(prevEvents);
    const focusGoalHours = 16;
    const recommendation =
      current.meetingHours > previous.meetingHours + 2
        ? "Meeting load is up vs last week. Consider consolidating recurring reviews."
        : current.focusHours < focusGoalHours * 0.6
          ? "Focus time is below your 16h weekly goal. Block mornings for deep work."
          : "Nice balance this week. Keep protecting your focus blocks.";

    res.json({
      weekStart: from.toISOString(),
      weekEnd: to.toISOString(),
      current,
      previous,
      deltas: {
        meetingHours: Math.round((current.meetingHours - previous.meetingHours) * 10) / 10,
        focusHours: Math.round((current.focusHours - previous.focusHours) * 10) / 10,
      },
      focusGoalHours,
      recommendation,
    });
  } catch (err) {
    next(err);
  }
});

analyticsRouter.get("/meeting-requests", async (req, res, next) => {
  try {
    const requests = await prisma.meetingRequest.findMany({
      where: { userId: req.user!.id },
      orderBy: { createdAt: "desc" },
      take: 50,
      include: {
        createdEvent: {
          select: { id: true, title: true, startTime: true, endTime: true },
        },
      },
    });
    res.json({ requests });
  } catch (err) {
    next(err);
  }
});

analyticsRouter.get("/audit", async (req, res, next) => {
  try {
    const logs = await prisma.auditLog.findMany({
      where: { userId: req.user!.id },
      orderBy: { createdAt: "desc" },
      take: 50,
    });
    res.json({ logs });
  } catch (err) {
    next(err);
  }
});
