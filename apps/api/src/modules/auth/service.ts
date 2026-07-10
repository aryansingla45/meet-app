import { prisma } from "@meet/database";
import { encryptSecret } from "../../lib/crypto.js";
import { exchangeCode } from "./google.js";
import { google } from "googleapis";

export async function upsertUserFromGoogle(code: string) {
  const { client, tokens } = await exchangeCode(code);
  const oauth2 = google.oauth2({ version: "v2", auth: client });
  const { data: profile } = await oauth2.userinfo.get();

  if (!profile.id || !profile.email) {
    throw new Error("Google profile missing id/email");
  }

  const user = await prisma.user.upsert({
    where: { email: profile.email },
    update: {
      googleId: profile.id,
      name: profile.name ?? undefined,
      avatarUrl: profile.picture ?? undefined,
    },
    create: {
      email: profile.email,
      googleId: profile.id,
      name: profile.name ?? profile.email,
      avatarUrl: profile.picture ?? undefined,
      timezone: "UTC",
      schedulingPreferences: { create: {} },
    },
  });

  if (tokens.access_token) {
    const calendarApi = google.calendar({ version: "v3", auth: client });
    const primary = await calendarApi.calendarList.get({ calendarId: "primary" });
    const externalId = primary.data.id ?? "primary";

    await prisma.calendar.upsert({
      where: {
        provider_externalCalendarId: {
          provider: "google",
          externalCalendarId: externalId,
        },
      },
      update: {
        userId: user.id,
        accessToken: encryptSecret(tokens.access_token),
        refreshToken: tokens.refresh_token
          ? encryptSecret(tokens.refresh_token)
          : undefined,
        tokenExpiry: tokens.expiry_date
          ? new Date(tokens.expiry_date)
          : null,
        isPrimary: true,
        syncEnabled: true,
        name: primary.data.summary ?? "Primary",
      },
      create: {
        userId: user.id,
        provider: "google",
        externalCalendarId: externalId,
        accessToken: encryptSecret(tokens.access_token),
        refreshToken: tokens.refresh_token
          ? encryptSecret(tokens.refresh_token)
          : null,
        tokenExpiry: tokens.expiry_date
          ? new Date(tokens.expiry_date)
          : null,
        isPrimary: true,
        syncEnabled: true,
        name: primary.data.summary ?? "Primary",
      },
    });
  }

  await prisma.auditLog.create({
    data: {
      userId: user.id,
      action: "auth.login",
      resourceType: "user",
      resourceId: user.id,
    },
  });

  return user;
}

export async function ensureDevUser() {
  return prisma.user.upsert({
    where: { email: "demo@meet.app" },
    update: {},
    create: {
      email: "demo@meet.app",
      name: "Demo User",
      timezone: "America/New_York",
      schedulingPreferences: { create: {} },
    },
  });
}
