import { Queue, Worker } from "bullmq";
import { prisma } from "@meet/database";
import { env } from "../config/env.js";
import { syncGoogleCalendar } from "../modules/calendars/sync.js";
import { syncOutlookCalendar } from "../modules/calendars/outlook-sync.js";
import { logger } from "../lib/logger.js";

const connection = {
  host: new URL(env.redisUrl).hostname,
  port: Number(new URL(env.redisUrl).port || 6379),
  maxRetriesPerRequest: null as null,
};

export const calendarSyncQueue = new Queue("calendar-sync", { connection });

let workerStarted = false;

export function startSyncWorker() {
  if (workerStarted) return;
  workerStarted = true;

  const worker = new Worker(
    "calendar-sync",
    async (job) => {
      const { calendarId } = job.data as { calendarId: string };
      const calendar = await prisma.calendar.findUnique({
        where: { id: calendarId },
      });
      if (!calendar) return { skipped: true };
      if (calendar.provider === "outlook") {
        return syncOutlookCalendar(calendarId);
      }
      return syncGoogleCalendar(calendarId);
    },
    { connection, concurrency: 3 },
  );

  worker.on("failed", (job, err) => {
    logger.error({ jobId: job?.id, err: err.message }, "Sync job failed");
  });

  logger.info("Calendar sync worker started");
}

export async function enqueueCalendarSync(calendarId: string) {
  await calendarSyncQueue.add(
    "sync",
    { calendarId },
    {
      removeOnComplete: 100,
      removeOnFail: 50,
      attempts: 3,
      backoff: { type: "exponential", delay: 2000 },
    },
  );
}

export async function scheduleRecurringSync(calendarId: string) {
  await calendarSyncQueue.add(
    "sync",
    { calendarId },
    {
      repeat: { every: 30 * 60 * 1000 },
      jobId: `repeat-${calendarId}`,
      removeOnComplete: 50,
    },
  );
}
