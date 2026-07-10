import { google, type calendar_v3 } from "googleapis";
import { prisma } from "@meet/database";
import { decryptSecret, encryptSecret } from "../../lib/crypto.js";
import { clientFromTokens } from "../auth/google.js";
import { AppError } from "../../middleware/error.js";

async function getAuthedClient(calendarId: string) {
  const calendar = await prisma.calendar.findUnique({ where: { id: calendarId } });
  if (!calendar || calendar.provider !== "google") {
    throw new AppError(404, "not_found", "Google calendar not found");
  }
  if (!calendar.accessToken) {
    throw new AppError(400, "no_token", "Calendar has no access token");
  }

  const accessToken = decryptSecret(calendar.accessToken);
  const refreshToken = calendar.refreshToken
    ? decryptSecret(calendar.refreshToken)
    : undefined;

  const client = clientFromTokens({
    access_token: accessToken,
    refresh_token: refreshToken,
    expiry_date: calendar.tokenExpiry?.getTime(),
  });

  client.on("tokens", async (tokens) => {
    await prisma.calendar.update({
      where: { id: calendar.id },
      data: {
        accessToken: tokens.access_token
          ? encryptSecret(tokens.access_token)
          : undefined,
        refreshToken: tokens.refresh_token
          ? encryptSecret(tokens.refresh_token)
          : undefined,
        tokenExpiry: tokens.expiry_date
          ? new Date(tokens.expiry_date)
          : undefined,
      },
    });
  });

  return { calendar, client, api: google.calendar({ version: "v3", auth: client }) };
}

function mapAttendees(attendees?: calendar_v3.Schema$EventAttendee[] | null) {
  return (attendees ?? []).map((a) => ({
    email: a.email ?? "",
    name: a.displayName ?? undefined,
    optional: a.optional ?? false,
    responseStatus: (a.responseStatus as string) ?? "no_response",
  }));
}

function eventTimes(event: calendar_v3.Schema$Event) {
  const start = event.start?.dateTime
    ? new Date(event.start.dateTime)
    : event.start?.date
      ? new Date(`${event.start.date}T00:00:00.000Z`)
      : null;
  const end = event.end?.dateTime
    ? new Date(event.end.dateTime)
    : event.end?.date
      ? new Date(`${event.end.date}T23:59:59.000Z`)
      : null;
  return {
    start,
    end,
    isAllDay: Boolean(event.start?.date && !event.start?.dateTime),
  };
}

export async function syncGoogleCalendar(calendarId: string) {
  const { calendar, api } = await getAuthedClient(calendarId);

  const params: calendar_v3.Params$Resource$Events$List = {
    calendarId: calendar.externalCalendarId,
    singleEvents: true,
    showDeleted: true,
    maxResults: 250,
  };

  if (calendar.syncState) {
    params.syncToken = calendar.syncState;
  } else {
    const timeMin = new Date();
    timeMin.setMonth(timeMin.getMonth() - 1);
    const timeMax = new Date();
    timeMax.setMonth(timeMax.getMonth() + 6);
    params.timeMin = timeMin.toISOString();
    params.timeMax = timeMax.toISOString();
  }

  let pageToken: string | undefined;
  let nextSyncToken: string | undefined | null;
  let upserted = 0;
  let deleted = 0;

  try {
    do {
      const res = await api.events.list({ ...params, pageToken });
      const items = res.data.items ?? [];
      nextSyncToken = res.data.nextSyncToken;
      pageToken = res.data.nextPageToken ?? undefined;

      for (const item of items) {
        if (!item.id) continue;

        if (item.status === "cancelled") {
          await prisma.event.deleteMany({
            where: {
              calendarId: calendar.id,
              externalEventId: item.id,
            },
          });
          deleted += 1;
          continue;
        }

        const { start, end, isAllDay } = eventTimes(item);
        if (!start || !end) continue;

        const existing = await prisma.event.findFirst({
          where: {
            calendarId: calendar.id,
            externalEventId: item.id,
          },
        });

        const attendeesJson = mapAttendees(item.attendees);
        const data = {
          title: item.summary ?? "(No title)",
          description: item.description ?? null,
          startTime: start,
          endTime: end,
          isAllDay,
          location: item.location ?? null,
          attendeesJson,
          organizer: item.organizer?.email ?? null,
          lastSyncedAt: new Date(),
        };

        if (existing) {
          await prisma.event.update({
            where: { id: existing.id },
            data,
          });
        } else {
          await prisma.event.create({
            data: {
              ...data,
              calendarId: calendar.id,
              externalEventId: item.id,
            },
          });
        }
        upserted += 1;
      }
    } while (pageToken);
  } catch (err: unknown) {
    const status = (err as { code?: number }).code;
    if (status === 410) {
      await prisma.calendar.update({
        where: { id: calendar.id },
        data: { syncState: null },
      });
      return syncGoogleCalendar(calendarId);
    }
    throw err;
  }

  await prisma.calendar.update({
    where: { id: calendar.id },
    data: {
      syncState: nextSyncToken ?? calendar.syncState,
      lastSyncedAt: new Date(),
    },
  });

  return { upserted, deleted, calendarId: calendar.id };
}

export async function pushEventToGoogle(eventId: string) {
  const event = await prisma.event.findUnique({
    where: { id: eventId },
    include: { calendar: true },
  });
  if (!event || event.calendar.provider !== "google") {
    throw new AppError(404, "not_found", "Event/calendar not found");
  }

  const { api, calendar } = await getAuthedClient(event.calendarId);
  const body: calendar_v3.Schema$Event = {
    summary: event.title,
    description: event.description ?? undefined,
    location: event.location ?? undefined,
    start: event.isAllDay
      ? { date: event.startTime.toISOString().slice(0, 10) }
      : { dateTime: event.startTime.toISOString() },
    end: event.isAllDay
      ? { date: event.endTime.toISOString().slice(0, 10) }
      : { dateTime: event.endTime.toISOString() },
    attendees: (event.attendeesJson as { email: string }[]).map((a) => ({
      email: a.email,
    })),
  };

  if (event.externalEventId) {
    const updated = await api.events.patch({
      calendarId: calendar.externalCalendarId,
      eventId: event.externalEventId,
      requestBody: body,
    });
    await prisma.event.update({
      where: { id: event.id },
      data: { lastSyncedAt: new Date(), externalEventId: updated.data.id },
    });
    return updated.data;
  }

  const created = await api.events.insert({
    calendarId: calendar.externalCalendarId,
    requestBody: body,
    sendUpdates: "all",
  });

  await prisma.event.update({
    where: { id: event.id },
    data: {
      externalEventId: created.data.id,
      lastSyncedAt: new Date(),
    },
  });

  return created.data;
}

export { getAuthedClient };
