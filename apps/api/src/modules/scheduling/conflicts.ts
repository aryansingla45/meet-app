import { prisma } from "@meet/database";

export async function findConflicts(
  calendarId: string,
  startTime: Date,
  endTime: Date,
  excludeEventId?: string,
) {
  return prisma.event.findMany({
    where: {
      calendarId,
      id: excludeEventId ? { not: excludeEventId } : undefined,
      startTime: { lt: endTime },
      endTime: { gt: startTime },
    },
    orderBy: { startTime: "asc" },
  });
}

export async function findConflictsForUser(
  userId: string,
  startTime: Date,
  endTime: Date,
  excludeEventId?: string,
) {
  return prisma.event.findMany({
    where: {
      calendar: { userId },
      id: excludeEventId ? { not: excludeEventId } : undefined,
      startTime: { lt: endTime },
      endTime: { gt: startTime },
    },
    orderBy: { startTime: "asc" },
  });
}
