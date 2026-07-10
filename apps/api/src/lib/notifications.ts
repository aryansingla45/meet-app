import { prisma, type Prisma } from "@meet/database";
import { getRedis } from "./redis.js";
import { logger } from "./logger.js";

export type NotificationInput = {
  userId: string;
  type: string;
  title: string;
  body?: string;
  payload?: Record<string, unknown>;
};

export async function createNotification(input: NotificationInput) {
  const notification = await prisma.notification.create({
    data: {
      userId: input.userId,
      type: input.type,
      title: input.title,
      body: input.body,
      payloadJson: (input.payload ?? {}) as Prisma.InputJsonValue,
    },
  });

  try {
    const redis = getRedis();
    if (redis.status !== "ready") {
      await redis.connect();
    }
    await redis.publish(
      `notifications:${input.userId}`,
      JSON.stringify(notification),
    );
  } catch (err) {
    logger.warn({ err }, "Failed to publish notification");
  }

  return notification;
}

export async function notifyConflicts(
  userId: string,
  eventTitle: string,
  conflictTitles: string[],
) {
  if (conflictTitles.length === 0) return null;
  return createNotification({
    userId,
    type: "conflict",
    title: `Conflict: ${eventTitle}`,
    body: `Overlaps with: ${conflictTitles.join(", ")}`,
    payload: { conflictTitles },
  });
}
