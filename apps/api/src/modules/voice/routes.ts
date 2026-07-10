import { Router } from "express";
import multer from "multer";
import OpenAI from "openai";
import { z } from "zod";
import { requireAuth } from "../../middleware/auth.js";
import { AppError, validateBody } from "../../middleware/error.js";
import {
  elevenLabsConfigured,
  env,
  openaiConfigured,
} from "../../config/env.js";
import { parseSchedulingRequest } from "../scheduling/nlu.js";
import { proposeTimes } from "../scheduling/propose.js";
import { findConflictsForUser } from "../scheduling/conflicts.js";
import { prisma } from "@meet/database";

export const voiceRouter = Router();
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: 12 * 1024 * 1024 },
});

voiceRouter.use(requireAuth);

voiceRouter.get("/status", (_req, res) => {
  res.json({
    whisper: openaiConfigured(),
    elevenLabs: elevenLabsConfigured(),
    browserFallback: true,
  });
});

voiceRouter.post(
  "/transcribe",
  upload.single("audio"),
  async (req, res, next) => {
    try {
      if (!req.file) {
        throw new AppError(400, "bad_request", "audio file required");
      }

      if (!openaiConfigured()) {
        throw new AppError(
          503,
          "whisper_unavailable",
          "OPENAI_API_KEY not set. Use browser speech recognition instead.",
        );
      }

      const client = new OpenAI({ apiKey: env.openaiApiKey });
      const file = new File([req.file.buffer], req.file.originalname || "audio.webm", {
        type: req.file.mimetype || "audio/webm",
      });
      const result = await client.audio.transcriptions.create({
        file,
        model: "whisper-1",
      });

      res.json({ text: result.text, engine: "whisper" });
    } catch (err) {
      next(err);
    }
  },
);

const speakSchema = z.object({
  text: z.string().min(1).max(1000),
});

voiceRouter.post("/speak", validateBody(speakSchema), async (req, res, next) => {
  try {
    if (!elevenLabsConfigured()) {
      res.json({
        engine: "browser",
        text: req.body.text,
        audioBase64: null,
      });
      return;
    }

    const response = await fetch(
      `https://api.elevenlabs.io/v1/text-to-speech/${env.elevenLabsVoiceId}`,
      {
        method: "POST",
        headers: {
          "xi-api-key": env.elevenLabsApiKey,
          "Content-Type": "application/json",
          Accept: "audio/mpeg",
        },
        body: JSON.stringify({
          text: req.body.text,
          model_id: "eleven_monolingual_v1",
        }),
      },
    );

    if (!response.ok) {
      throw new AppError(502, "tts_failed", "ElevenLabs TTS failed");
    }

    const buffer = Buffer.from(await response.arrayBuffer());
    res.json({
      engine: "elevenlabs",
      text: req.body.text,
      audioBase64: buffer.toString("base64"),
      mimeType: "audio/mpeg",
    });
  } catch (err) {
    next(err);
  }
});

const voiceParseSchema = z.object({
  text: z.string().min(1).max(2000),
  timezone: z.string().optional(),
});

voiceRouter.post(
  "/parse",
  validateBody(voiceParseSchema),
  async (req, res, next) => {
    const started = Date.now();
    try {
      const timezone = req.body.timezone ?? req.user!.timezone ?? "UTC";
      const intent = await parseSchedulingRequest(req.body.text, timezone);

      const meetingRequest = await prisma.meetingRequest.create({
        data: {
          userId: req.user!.id,
          requestText: req.body.text,
          requestType: intent.intent,
          parsedIntent: intent,
          status: "parsed",
          processingTimeMs: Date.now() - started,
        },
      });

      let proposals: Awaited<ReturnType<typeof proposeTimes>> = [];
      let conflicts: Awaited<ReturnType<typeof findConflictsForUser>> = [];

      if (
        (intent.intent === "schedule" || intent.intent === "focus_block") &&
        intent.startTime &&
        intent.endTime
      ) {
        conflicts = await findConflictsForUser(
          req.user!.id,
          new Date(intent.startTime),
          new Date(intent.endTime),
        );
      }

      if (
        (intent.intent === "schedule" || intent.intent === "focus_block") &&
        (!intent.startTime || conflicts.length > 0)
      ) {
        proposals = await proposeTimes(req.user!.id, {
          durationMinutes: intent.durationMinutes ?? 30,
          count: 3,
        });
      }

      const confirmation =
        intent.intent === "focus_block"
          ? `Got it. I'll block ${intent.durationMinutes ?? 30} minutes for ${intent.title ?? "focus"}.`
          : intent.intent === "schedule"
            ? `I heard: schedule ${intent.title ?? "a meeting"}${intent.durationMinutes ? ` for ${intent.durationMinutes} minutes` : ""}.`
            : `I understood intent ${intent.intent}.`;

      res.json({
        meetingRequestId: meetingRequest.id,
        intent,
        conflicts,
        proposals,
        confirmation,
      });
    } catch (err) {
      next(err);
    }
  },
);
