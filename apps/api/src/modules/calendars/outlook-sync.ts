import { prisma } from "@meet/database";
import { encryptSecret, decryptSecret } from "../../lib/crypto.js";
import { AppError } from "../../middleware/error.js";
import {
  exchangeMicrosoftCode,
  fetchMicrosoftProfile,
  refreshMicrosoftToken,
} from "../auth/microsoft.js";

type GraphEvent = {
  id: string;
  subject?: string;
  bodyPreview?: string;
  start?: { dateTime?: string; timeZone?: string };
  end?: { dateTime?: string; timeZone?: string };
  location?: { displayName?: string };
  isAllDay?: boolean;
  isCancelled?: boolean;
  organizer?: { emailAddress?: { address?: string } };
  attendees?: Array<{
    emailAddress?: { address?: string; name?: string };
    type?: string;
    status?: { response?: string };
  }>;
  "@removed"?: { reason?: string };
};

async function getAccessToken(calendarId: string) {
  const calendar = await prisma.calendar.findUnique({ where: { id: calendarId } });
  if (!calendar || calendar.provider !== "outlook") {
    throw new AppError(404, "not_found", "Outlook calendar not found");
  }
  if (!calendar.accessToken) {
    throw new AppError(400, "no_token", "No Outlook access token");
  }

  let accessToken = decryptSecret(calendar.accessToken);
  const expired =
    calendar.tokenExpiry && calendar.tokenExpiry.getTime() < Date.now() + 60_000;

  if (expired && calendar.refreshToken) {
    const refreshed = await refreshMicrosoftToken(
      decryptSecret(calendar.refreshToken),
    );
    accessToken = refreshed.access_token;
    await prisma.calendar.update({
      where: { id: calendar.id },
      data: {
        accessToken: encryptSecret(refreshed.access_token),
        refreshToken: refreshed.refresh_token
          ? encryptSecret(refreshed.refresh_token)
          : undefined,
        tokenExpiry: new Date(Date.now() + refreshed.expires_in * 1000),
      },
    });
  }

  return { calendar, accessToken };
}

export async function upsertUserFromMicrosoft(code: string) {
  const tokens = await exchangeMicrosoftCode(code);
  const profile = await fetchMicrosoftProfile(tokens.access_token);
  const email = profile.mail ?? profile.userPrincipalName;
  if (!email) {
    throw new AppError(400, "bad_profile", "Microsoft profile missing email");
  }

  const user = await prisma.user.upsert({
    where: { email },
    update: {
      name: profile.displayName ?? undefined,
    },
    create: {
      email,
      name: profile.displayName ?? email,
      timezone: "UTC",
      schedulingPreferences: { create: {} },
    },
  });

  await prisma.calendar.upsert({
    where: {
      provider_externalCalendarId: {
        provider: "outlook",
        externalCalendarId: profile.id,
      },
    },
    update: {
      userId: user.id,
      accessToken: encryptSecret(tokens.access_token),
      refreshToken: tokens.refresh_token
        ? encryptSecret(tokens.refresh_token)
        : undefined,
      tokenExpiry: new Date(Date.now() + tokens.expires_in * 1000),
      isPrimary: true,
      syncEnabled: true,
      name: "Outlook Calendar",
    },
    create: {
      userId: user.id,
      provider: "outlook",
      externalCalendarId: profile.id,
      accessToken: encryptSecret(tokens.access_token),
      refreshToken: tokens.refresh_token
        ? encryptSecret(tokens.refresh_token)
        : null,
      tokenExpiry: new Date(Date.now() + tokens.expires_in * 1000),
      isPrimary: true,
      syncEnabled: true,
      name: "Outlook Calendar",
    },
  });

  await prisma.auditLog.create({
    data: {
      userId: user.id,
      action: "auth.microsoft_login",
      resourceType: "user",
      resourceId: user.id,
    },
  });

  return user;
}

export async function syncOutlookCalendar(calendarId: string) {
  const { calendar, accessToken } = await getAccessToken(calendarId);

  const start = new Date();
  start.setMonth(start.getMonth() - 1);
  const end = new Date();
  end.setMonth(end.getMonth() + 6);

  let url =
    calendar.syncState ??
    `https://graph.microsoft.com/v1.0/me/calendarView/delta?startDateTime=${encodeURIComponent(start.toISOString())}&endDateTime=${encodeURIComponent(end.toISOString())}`;

  let upserted = 0;
  let deleted = 0;
  let nextLink: string | undefined;
  let deltaLink: string | undefined;

  do {
    const res = await fetch(url, {
      headers: {
        Authorization: `Bearer ${accessToken}`,
        Prefer: 'odata.maxpagesize=50, outlook.body-content-type="text"',
      },
    });

    if (!res.ok) {
      if (res.status === 410) {
        await prisma.calendar.update({
          where: { id: calendar.id },
          data: { syncState: null },
        });
        return syncOutlookCalendar(calendarId);
      }
      throw new AppError(res.status, "graph_error", "Outlook sync failed");
    }

    const data = (await res.json()) as {
      value?: GraphEvent[];
      "@odata.nextLink"?: string;
      "@odata.deltaLink"?: string;
    };

    for (const item of data.value ?? []) {
      if (item["@removed"] || item.isCancelled) {
        await prisma.event.deleteMany({
          where: { calendarId: calendar.id, externalEventId: item.id },
        });
        deleted += 1;
        continue;
      }

      const startTime = item.start?.dateTime
        ? new Date(`${item.start.dateTime}Z`.replace("ZZ", "Z"))
        : null;
      const endTime = item.end?.dateTime
        ? new Date(`${item.end.dateTime}Z`.replace("ZZ", "Z"))
        : null;
      if (!startTime || !endTime) continue;

      // Graph returns local datetime without Z sometimes — parse carefully
      const startParsed = new Date(item.start!.dateTime!);
      const endParsed = new Date(item.end!.dateTime!);

      const attendeesJson = (item.attendees ?? []).map((a) => ({
        email: a.emailAddress?.address ?? "",
        name: a.emailAddress?.name,
        optional: a.type === "optional",
        responseStatus: a.status?.response ?? "no_response",
      }));

      const existing = await prisma.event.findFirst({
        where: { calendarId: calendar.id, externalEventId: item.id },
      });

      const payload = {
        title: item.subject ?? "(No title)",
        description: item.bodyPreview ?? null,
        startTime: Number.isNaN(startParsed.getTime()) ? startTime : startParsed,
        endTime: Number.isNaN(endParsed.getTime()) ? endTime : endParsed,
        isAllDay: item.isAllDay ?? false,
        location: item.location?.displayName ?? null,
        attendeesJson,
        organizer: item.organizer?.emailAddress?.address ?? null,
        lastSyncedAt: new Date(),
      };

      if (existing) {
        await prisma.event.update({ where: { id: existing.id }, data: payload });
      } else {
        await prisma.event.create({
          data: {
            ...payload,
            calendarId: calendar.id,
            externalEventId: item.id,
          },
        });
      }
      upserted += 1;
    }

    nextLink = data["@odata.nextLink"];
    deltaLink = data["@odata.deltaLink"] ?? deltaLink;
    url = nextLink ?? "";
  } while (nextLink);

  await prisma.calendar.update({
    where: { id: calendar.id },
    data: {
      syncState: deltaLink ?? calendar.syncState,
      lastSyncedAt: new Date(),
    },
  });

  return { upserted, deleted, calendarId: calendar.id };
}

export async function pushEventToOutlook(eventId: string) {
  const event = await prisma.event.findUnique({
    where: { id: eventId },
    include: { calendar: true },
  });
  if (!event || event.calendar.provider !== "outlook") {
    throw new AppError(404, "not_found", "Outlook event not found");
  }

  const { accessToken } = await getAccessToken(event.calendarId);
  const body = {
    subject: event.title,
    body: {
      contentType: "text",
      content: event.description ?? "",
    },
    start: {
      dateTime: event.startTime.toISOString().replace(/\.\d{3}Z$/, ""),
      timeZone: "UTC",
    },
    end: {
      dateTime: event.endTime.toISOString().replace(/\.\d{3}Z$/, ""),
      timeZone: "UTC",
    },
    location: event.location
      ? { displayName: event.location }
      : undefined,
    attendees: (event.attendeesJson as { email: string }[]).map((a) => ({
      emailAddress: { address: a.email },
      type: "required",
    })),
    showAs: event.isFocusBlock ? "busy" : "busy",
    categories: event.isFocusBlock ? ["Focus time"] : [],
  };

  if (event.externalEventId) {
    const res = await fetch(
      `https://graph.microsoft.com/v1.0/me/events/${event.externalEventId}`,
      {
        method: "PATCH",
        headers: {
          Authorization: `Bearer ${accessToken}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify(body),
      },
    );
    if (!res.ok) {
      throw new AppError(res.status, "graph_error", "Outlook update failed");
    }
    return res.json();
  }

  const res = await fetch("https://graph.microsoft.com/v1.0/me/events", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new AppError(res.status, "graph_error", "Outlook create failed");
  }
  const created = (await res.json()) as { id: string };
  await prisma.event.update({
    where: { id: event.id },
    data: { externalEventId: created.id, lastSyncedAt: new Date() },
  });
  return created;
}
