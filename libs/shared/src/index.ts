import { z } from "zod";

export const healthResponseSchema = z.object({
  status: z.enum(["ok", "degraded", "error"]),
  service: z.string(),
  version: z.string(),
  timestamp: z.string(),
  checks: z
    .object({
      database: z.enum(["up", "down"]).optional(),
      redis: z.enum(["up", "down"]).optional(),
    })
    .optional(),
});

export type HealthResponse = z.infer<typeof healthResponseSchema>;

export const calendarProviderSchema = z.enum(["google", "outlook", "caldav"]);
export type CalendarProvider = z.infer<typeof calendarProviderSchema>;

export const attendeeSchema = z.object({
  email: z.string().email(),
  name: z.string().optional(),
  optional: z.boolean().optional(),
  responseStatus: z
    .enum(["accepted", "declined", "tentative", "no_response"])
    .optional(),
});

export type Attendee = z.infer<typeof attendeeSchema>;

export const createEventSchema = z.object({
  title: z.string().min(1).max(500),
  description: z.string().max(5000).optional(),
  startTime: z.string().datetime(),
  endTime: z.string().datetime(),
  location: z.string().max(500).optional(),
  attendees: z.array(attendeeSchema).default([]),
  isFocusBlock: z.boolean().optional(),
  calendarId: z.string().uuid().optional(),
});

export type CreateEventInput = z.infer<typeof createEventSchema>;

export const parseRequestSchema = z.object({
  text: z.string().min(1).max(2000),
  timezone: z.string().optional(),
});

export type ParseRequestInput = z.infer<typeof parseRequestSchema>;

export const parsedIntentSchema = z.object({
  intent: z.enum([
    "schedule",
    "check_availability",
    "reschedule",
    "cancel",
    "focus_block",
    "unknown",
  ]),
  title: z.string().optional(),
  attendees: z.array(z.string()).default([]),
  durationMinutes: z.number().int().positive().optional(),
  date: z.string().optional(),
  time: z.string().optional(),
  startTime: z.string().datetime().optional(),
  endTime: z.string().datetime().optional(),
  confidence: z.number().min(0).max(1),
  notes: z.string().optional(),
});

export type ParsedIntent = z.infer<typeof parsedIntentSchema>;

export const proposeTimesSchema = z.object({
  durationMinutes: z.number().int().positive().default(30),
  attendeeEmails: z.array(z.string().email()).default([]),
  earliestStart: z.string().datetime().optional(),
  latestEnd: z.string().datetime().optional(),
  count: z.number().int().min(1).max(10).default(3),
});

export type ProposeTimesInput = z.infer<typeof proposeTimesSchema>;

export const timeSlotSchema = z.object({
  startTime: z.string().datetime(),
  endTime: z.string().datetime(),
  score: z.number().optional(),
});

export type TimeSlot = z.infer<typeof timeSlotSchema>;

export const apiErrorSchema = z.object({
  error: z.string(),
  message: z.string(),
  details: z.unknown().optional(),
});

export type ApiError = z.infer<typeof apiErrorSchema>;

export const API_VERSION = "v1" as const;
export const APP_NAME = "Meet" as const;
export const APP_VERSION = "0.1.0" as const;
