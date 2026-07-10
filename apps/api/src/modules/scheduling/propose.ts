import { addDays, addMinutes, setHours, setMinutes, startOfDay } from "date-fns";
import { toZonedTime, fromZonedTime } from "date-fns-tz";
import { prisma } from "@meet/database";
import type { TimeSlot } from "@meet/shared";
import { findConflictsForUser } from "./conflicts.js";

function parseHm(hm: string) {
  const [h, m] = hm.split(":").map(Number);
  return { h: h ?? 9, m: m ?? 0 };
}

export async function proposeTimes(
  userId: string,
  opts: {
    durationMinutes: number;
    earliestStart?: Date;
    latestEnd?: Date;
    count?: number;
  },
): Promise<TimeSlot[]> {
  const user = await prisma.user.findUniqueOrThrow({ where: { id: userId } });
  const prefs = await prisma.schedulingPreferences.findUnique({
    where: { userId },
  });

  const tz = user.timezone || "UTC";
  const duration = opts.durationMinutes;
  const count = opts.count ?? 3;
  const gap = prefs?.minMeetingGapMinutes ?? 15;
  const workStart = parseHm(user.workHoursStart);
  const workEnd = parseHm(
    prefs?.noMeetingAfterTime ?? user.workHoursEnd,
  );

  const now = new Date();
  let cursor = opts.earliestStart ?? addMinutes(now, 30);
  const latest =
    opts.latestEnd ?? addDays(cursor, 14);

  const slots: TimeSlot[] = [];

  while (slots.length < count && cursor < latest) {
    const zoned = toZonedTime(cursor, tz);
    const dayStart = startOfDay(zoned);
    const windowStart = fromZonedTime(
      setMinutes(setHours(dayStart, workStart.h), workStart.m),
      tz,
    );
    const windowEnd = fromZonedTime(
      setMinutes(setHours(dayStart, workEnd.h), workEnd.m),
      tz,
    );

    let slotStart = cursor < windowStart ? windowStart : cursor;
    // snap to 15-min grid
    const snap = 15 - (slotStart.getMinutes() % 15 || 15);
    if (snap !== 15) {
      slotStart = addMinutes(slotStart, snap === 0 ? 0 : snap);
    }

    while (addMinutes(slotStart, duration) <= windowEnd && slots.length < count) {
      const slotEnd = addMinutes(slotStart, duration);
      if (slotEnd > latest) break;

      const conflicts = await findConflictsForUser(
        userId,
        addMinutes(slotStart, -gap),
        addMinutes(slotEnd, gap),
      );

      if (conflicts.length === 0) {
        const hour = toZonedTime(slotStart, tz).getHours();
        const score =
          hour >= 10 && hour <= 15 ? 0.95 : hour >= 9 && hour < 17 ? 0.8 : 0.5;
        slots.push({
          startTime: slotStart.toISOString(),
          endTime: slotEnd.toISOString(),
          score,
        });
      }

      slotStart = addMinutes(slotStart, 15);
    }

    cursor = fromZonedTime(startOfDay(addDays(dayStart, 1)), tz);
  }

  return slots.sort((a, b) => (b.score ?? 0) - (a.score ?? 0)).slice(0, count);
}
