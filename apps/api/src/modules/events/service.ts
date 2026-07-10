import { prisma } from "@meet/database";
import type { CreateEventInput } from "@meet/shared";
import { AppError } from "../../middleware/error.js";
import { pushEventToGoogle } from "../calendars/sync.js";
import { pushEventToOutlook } from "../calendars/outlook-sync.js";
import { findConflicts } from "../scheduling/conflicts.js";
import { notifyConflicts } from "../../lib/notifications.js";

export async function listEvents(
  userId: string,
  opts: { from?: Date; to?: Date; calendarId?: string },
) {
  const calendars = await prisma.calendar.findMany({
    where: {
      userId,
      ...(opts.calendarId ? { id: opts.calendarId } : {}),
    },
    select: { id: true },
  });
  const calendarIds = calendars.map((c) => c.id);
  if (calendarIds.length === 0) return [];

  return prisma.event.findMany({
    where: {
      calendarId: { in: calendarIds },
      ...(opts.from || opts.to
        ? {
            startTime: opts.to ? { lte: opts.to } : undefined,
            endTime: opts.from ? { gte: opts.from } : undefined,
          }
        : {}),
    },
    orderBy: { startTime: "asc" },
  });
}

export async function createEvent(userId: string, input: CreateEventInput) {
  const calendar = input.calendarId
    ? await prisma.calendar.findFirst({
        where: { id: input.calendarId, userId },
      })
    : await prisma.calendar.findFirst({
        where: { userId, isPrimary: true },
      });

  if (!calendar) {
    const local = await prisma.calendar.create({
      data: {
        userId,
        provider: "google",
        externalCalendarId: `local-${userId}`,
        name: "Local Calendar",
        isPrimary: true,
        syncEnabled: false,
      },
    });
    return createEventOnCalendar(
      userId,
      local.id,
      input,
      local.provider,
      false,
    );
  }

  return createEventOnCalendar(
    userId,
    calendar.id,
    input,
    calendar.provider,
    Boolean(calendar.accessToken),
  );
}

async function pushExternal(
  eventId: string,
  provider: string,
  enabled: boolean,
) {
  if (!enabled) return undefined;
  try {
    if (provider === "outlook") {
      await pushEventToOutlook(eventId);
    } else if (provider === "google") {
      await pushEventToGoogle(eventId);
    }
  } catch (err) {
    return err instanceof Error ? err.message : "External sync failed";
  }
  return undefined;
}

async function createEventOnCalendar(
  userId: string,
  calendarId: string,
  input: CreateEventInput,
  provider: string,
  pushExternalEnabled: boolean,
) {
  const startTime = new Date(input.startTime);
  const endTime = new Date(input.endTime);
  if (endTime <= startTime) {
    throw new AppError(400, "invalid_range", "endTime must be after startTime");
  }

  const conflicts = await findConflicts(calendarId, startTime, endTime);
  const title =
    input.isFocusBlock && !input.title.toLowerCase().includes("focus")
      ? `Focus: ${input.title}`
      : input.title;

  const event = await prisma.event.create({
    data: {
      calendarId,
      title,
      description: input.description,
      startTime,
      endTime,
      location: input.location,
      attendeesJson: input.attendees,
      isFocusBlock: input.isFocusBlock ?? false,
      createdByAi: false,
      colorTag: input.isFocusBlock ? "focus" : null,
      organizer: (await prisma.user.findUnique({ where: { id: userId } }))
        ?.email,
    },
  });

  if (input.attendees.length) {
    await prisma.eventAttendee.createMany({
      data: input.attendees.map((a) => ({
        eventId: event.id,
        attendeeEmail: a.email,
        isOptional: a.optional ?? false,
        responseStatus: a.responseStatus ?? "no_response",
      })),
    });
  }

  if (conflicts.length > 0) {
    await notifyConflicts(
      userId,
      event.title,
      conflicts.map((c) => c.title),
    );
  }

  const syncError = await pushExternal(
    event.id,
    provider,
    pushExternalEnabled,
  );

  await prisma.auditLog.create({
    data: {
      userId,
      action: input.isFocusBlock
        ? "event.focus_block_created"
        : "event.created",
      resourceType: "event",
      resourceId: event.id,
      changesJson: { title: event.title, startTime, endTime },
    },
  });

  return { event, conflicts, syncError };
}

export async function updateEvent(
  userId: string,
  eventId: string,
  patch: Partial<CreateEventInput>,
) {
  const event = await prisma.event.findFirst({
    where: { id: eventId, calendar: { userId } },
    include: { calendar: true },
  });
  if (!event) {
    throw new AppError(404, "not_found", "Event not found");
  }

  const startTime = patch.startTime
    ? new Date(patch.startTime)
    : event.startTime;
  const endTime = patch.endTime ? new Date(patch.endTime) : event.endTime;

  const conflicts = await findConflicts(
    event.calendarId,
    startTime,
    endTime,
    event.id,
  );

  const updated = await prisma.event.update({
    where: { id: event.id },
    data: {
      title: patch.title ?? undefined,
      description: patch.description,
      startTime,
      endTime,
      location: patch.location,
      attendeesJson: patch.attendees,
      isFocusBlock: patch.isFocusBlock,
      colorTag:
        patch.isFocusBlock === true
          ? "focus"
          : patch.isFocusBlock === false
            ? null
            : undefined,
    },
  });

  if (conflicts.length > 0) {
    await notifyConflicts(
      userId,
      updated.title,
      conflicts.map((c) => c.title),
    );
  }

  if (event.calendar.accessToken) {
    await pushExternal(updated.id, event.calendar.provider, true);
  }

  return { event: updated, conflicts };
}

export async function deleteEvent(userId: string, eventId: string) {
  const event = await prisma.event.findFirst({
    where: { id: eventId, calendar: { userId } },
    include: { calendar: true },
  });
  if (!event) {
    throw new AppError(404, "not_found", "Event not found");
  }

  if (event.externalEventId && event.calendar.accessToken) {
    try {
      if (event.calendar.provider === "google") {
        const { getAuthedClient } = await import("../calendars/sync.js");
        const { api, calendar } = await getAuthedClient(event.calendarId);
        await api.events.delete({
          calendarId: calendar.externalCalendarId,
          eventId: event.externalEventId,
          sendUpdates: "all",
        });
      }
    } catch {
      // continue with local delete
    }
  }

  await prisma.event.delete({ where: { id: event.id } });
  return { ok: true };
}
