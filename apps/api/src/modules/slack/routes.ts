import { createHmac, timingSafeEqual } from "node:crypto";
import { Router } from "express";
import { WebClient } from "@slack/web-api";
import { prisma } from "@meet/database";
import { env, slackConfigured } from "../../config/env.js";
import { AppError } from "../../middleware/error.js";
import { parseSchedulingRequest } from "../scheduling/nlu.js";
import { proposeTimes } from "../scheduling/propose.js";
import { createEvent } from "../events/service.js";
import { logger } from "../../lib/logger.js";

export const slackRouter = Router();

function verifySlackSignature(
  signature: string | undefined,
  timestamp: string | undefined,
  rawBody: string,
) {
  if (!signature || !timestamp) return false;
  const age = Math.abs(Date.now() / 1000 - Number(timestamp));
  if (age > 60 * 5) return false;

  const base = `v0:${timestamp}:${rawBody}`;
  const digest =
    "v0=" +
    createHmac("sha256", env.slackSigningSecret).update(base).digest("hex");

  try {
    return timingSafeEqual(Buffer.from(digest), Buffer.from(signature));
  } catch {
    return false;
  }
}

async function resolveSlackUser(slackUserId: string) {
  // Map Slack user → Meet user by email when possible
  if (!slackConfigured()) return null;
  const client = new WebClient(env.slackBotToken);
  const info = await client.users.info({ user: slackUserId });
  const email = info.user?.profile?.email;
  if (!email) return null;
  return prisma.user.findUnique({ where: { email } });
}

slackRouter.get("/status", (_req, res) => {
  res.json({ configured: slackConfigured() });
});

slackRouter.post("/commands", async (req, res, next) => {
  try {
    if (!slackConfigured()) {
      throw new AppError(503, "slack_not_configured", "Slack is not configured");
    }

    const rawBody =
      typeof req.body === "string"
        ? req.body
        : new URLSearchParams(req.body as Record<string, string>).toString();

    const valid = verifySlackSignature(
      req.header("x-slack-signature") ?? undefined,
      req.header("x-slack-request-timestamp") ?? undefined,
      // express.urlencoded already parsed — rebuild best-effort for local/dev
      rawBody,
    );

    // In development, allow unsigned commands for easier testing
    if (!valid && env.nodeEnv === "production") {
      throw new AppError(401, "invalid_signature", "Invalid Slack signature");
    }

    const command = String(req.body.command ?? "");
    const text = String(req.body.text ?? "").trim();
    const slackUserId = String(req.body.user_id ?? "");
    const responseUrl = String(req.body.response_url ?? "");

    // Ack within 3s
    res.status(200).json({
      response_type: "ephemeral",
      text: "Working on it…",
    });

    void (async () => {
      try {
        const user =
          (await resolveSlackUser(slackUserId)) ??
          (await prisma.user.findUnique({ where: { email: "demo@meet.app" } }));

        if (!user) {
          await postSlackResponse(responseUrl, "No linked Meet user found.");
          return;
        }

        if (command === "/my-schedule") {
          const from = new Date();
          const to = new Date(Date.now() + 24 * 60 * 60 * 1000);
          const events = await prisma.event.findMany({
            where: {
              calendar: { userId: user.id },
              startTime: { gte: from, lt: to },
            },
            orderBy: { startTime: "asc" },
            take: 10,
          });
          const lines =
            events.length === 0
              ? "No events in the next 24 hours."
              : events
                  .map(
                    (e) =>
                      `• ${e.title} — ${e.startTime.toISOString().slice(11, 16)} UTC`,
                  )
                  .join("\n");
          await postSlackResponse(responseUrl, `*Your schedule*\n${lines}`);
          return;
        }

        if (command === "/focus-mode") {
          const hours = Number(text.match(/(\d+)/)?.[1] ?? 2);
          const start = new Date(Date.now() + 15 * 60 * 1000);
          const end = new Date(start.getTime() + hours * 60 * 60 * 1000);
          await createEvent(user.id, {
            title: "Focus Block",
            startTime: start.toISOString(),
            endTime: end.toISOString(),
            attendees: [],
            isFocusBlock: true,
          });
          await postSlackResponse(
            responseUrl,
            `Blocked ${hours}h of focus time starting ${start.toISOString()}.`,
          );
          return;
        }

        if (command === "/schedule" || command.endsWith("schedule")) {
          const intent = await parseSchedulingRequest(
            text || "Schedule a 30 minute meeting tomorrow at 10am",
            user.timezone,
          );
          let start = intent.startTime;
          let end = intent.endTime;
          if (!start || !end) {
            const slots = await proposeTimes(user.id, {
              durationMinutes: intent.durationMinutes ?? 30,
              count: 1,
            });
            start = slots[0]?.startTime;
            end = slots[0]?.endTime;
          }
          if (!start || !end) {
            await postSlackResponse(
              responseUrl,
              "Couldn't find an open slot. Try a more specific time.",
            );
            return;
          }
          const result = await createEvent(user.id, {
            title: intent.title ?? "Meeting",
            startTime: start,
            endTime: end,
            attendees: (intent.attendees ?? []).map((a) => ({
              email: a.includes("@")
                ? a
                : `${a.replace(/\s+/g, ".").toLowerCase()}@example.com`,
            })),
            isFocusBlock: intent.intent === "focus_block",
          });
          await prisma.event.update({
            where: { id: result.event.id },
            data: { createdByAi: true },
          });
          await postSlackResponse(
            responseUrl,
            `Booked *${result.event.title}* from ${start} to ${end}.`,
          );
          return;
        }

        await postSlackResponse(
          responseUrl,
          `Unknown command ${command}. Try /schedule, /my-schedule, or /focus-mode.`,
        );
      } catch (err) {
        logger.error({ err }, "Slack command failed");
        await postSlackResponse(responseUrl, "Something went wrong.");
      }
    })();
  } catch (err) {
    next(err);
  }
});

/** Dev helper to simulate slash commands without Slack. */
slackRouter.post("/dev-command", async (req, res, next) => {
  try {
    if (env.nodeEnv === "production") {
      throw new AppError(404, "not_found", "Not available");
    }
    const { command, text, email } = req.body as {
      command: string;
      text?: string;
      email?: string;
    };
    req.body = {
      command,
      text: text ?? "",
      user_id: "U_DEV",
      response_url: "",
    };

    const user = await prisma.user.findUnique({
      where: { email: email ?? "demo@meet.app" },
    });
    if (!user) throw new AppError(404, "not_found", "User not found");

    if (command === "/my-schedule") {
      const events = await prisma.event.findMany({
        where: {
          calendar: { userId: user.id },
          startTime: { gte: new Date() },
        },
        orderBy: { startTime: "asc" },
        take: 5,
      });
      res.json({
        ok: true,
        message: events.map((e) => e.title).join(", ") || "No upcoming events",
        events,
      });
      return;
    }

    if (command === "/focus-mode") {
      const hours = Number(String(text ?? "2").match(/(\d+)/)?.[1] ?? 2);
      const start = new Date(Date.now() + 15 * 60 * 1000);
      const end = new Date(start.getTime() + hours * 60 * 60 * 1000);
      const result = await createEvent(user.id, {
        title: "Focus Block",
        startTime: start.toISOString(),
        endTime: end.toISOString(),
        attendees: [],
        isFocusBlock: true,
      });
      res.json({ ok: true, event: result.event });
      return;
    }

    const intent = await parseSchedulingRequest(
      text || "Schedule 30 min sync tomorrow at 10am",
      user.timezone,
    );
    const slots = await proposeTimes(user.id, {
      durationMinutes: intent.durationMinutes ?? 30,
      count: 1,
    });
    const start = intent.startTime ?? slots[0]?.startTime;
    const end = intent.endTime ?? slots[0]?.endTime;
    if (!start || !end) {
      res.json({ ok: false, intent });
      return;
    }
    const result = await createEvent(user.id, {
      title: intent.title ?? "Meeting",
      startTime: start,
      endTime: end,
      attendees: [],
      isFocusBlock: intent.intent === "focus_block",
    });
    res.json({ ok: true, intent, event: result.event });
  } catch (err) {
    next(err);
  }
});

async function postSlackResponse(responseUrl: string, text: string) {
  if (!responseUrl) {
    logger.info({ text }, "Slack response (no response_url)");
    return;
  }
  await fetch(responseUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ response_type: "ephemeral", text }),
  });
}
