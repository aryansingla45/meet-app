import { Router } from "express";
import { createEventSchema } from "@meet/shared";
import { requireAuth } from "../../middleware/auth.js";
import { validateBody, AppError } from "../../middleware/error.js";
import { idempotency } from "../../middleware/rate-limit.js";
import {
  createEvent,
  deleteEvent,
  listEvents,
  updateEvent,
} from "./service.js";
import { findConflicts } from "../scheduling/conflicts.js";
import { prisma } from "@meet/database";

export const eventsRouter = Router();

eventsRouter.use(requireAuth);
eventsRouter.use(idempotency());

eventsRouter.get("/", async (req, res, next) => {
  try {
    const from = req.query.from
      ? new Date(String(req.query.from))
      : undefined;
    const to = req.query.to ? new Date(String(req.query.to)) : undefined;
    const calendarId = req.query.calendarId
      ? String(req.query.calendarId)
      : undefined;
    const events = await listEvents(req.user!.id, { from, to, calendarId });
    res.json({ events });
  } catch (err) {
    next(err);
  }
});

eventsRouter.post("/", validateBody(createEventSchema), async (req, res, next) => {
  try {
    const result = await createEvent(req.user!.id, req.body);
    res.status(201).json(result);
  } catch (err) {
    next(err);
  }
});

eventsRouter.patch("/:id", async (req, res, next) => {
  try {
    const parsed = createEventSchema.partial().safeParse(req.body);
    if (!parsed.success) {
      throw new AppError(400, "validation_error", "Invalid body", {
        issues: parsed.error.issues,
      });
    }
    const result = await updateEvent(req.user!.id, req.params.id, parsed.data);
    res.json(result);
  } catch (err) {
    next(err);
  }
});

eventsRouter.delete("/:id", async (req, res, next) => {
  try {
    const result = await deleteEvent(req.user!.id, req.params.id);
    res.json(result);
  } catch (err) {
    next(err);
  }
});

eventsRouter.get("/:id/conflicts", async (req, res, next) => {
  try {
    const event = await prisma.event.findFirst({
      where: { id: req.params.id, calendar: { userId: req.user!.id } },
    });
    if (!event) {
      throw new AppError(404, "not_found", "Event not found");
    }
    const conflicts = await findConflicts(
      event.calendarId,
      event.startTime,
      event.endTime,
      event.id,
    );
    res.json({ conflicts });
  } catch (err) {
    next(err);
  }
});

eventsRouter.post("/:id/reschedule", async (req, res, next) => {
  try {
    const { startTime, endTime } = req.body as {
      startTime?: string;
      endTime?: string;
    };
    if (!startTime || !endTime) {
      throw new AppError(400, "validation_error", "startTime and endTime required");
    }
    const result = await updateEvent(req.user!.id, req.params.id, {
      startTime,
      endTime,
    });
    res.json(result);
  } catch (err) {
    next(err);
  }
});
