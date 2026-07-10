import Anthropic from "@anthropic-ai/sdk";
import { addDays, addMinutes, nextDay, setHours, setMinutes, startOfDay } from "date-fns";
import { fromZonedTime, toZonedTime } from "date-fns-tz";
import {
  parsedIntentSchema,
  type ParsedIntent,
} from "@meet/shared";
import { anthropicConfigured, env } from "../../config/env.js";

const SYSTEM = `You are a calendar scheduling NLU. Extract structured intent from user text.
Return ONLY valid JSON matching:
{
  "intent": "schedule"|"check_availability"|"reschedule"|"cancel"|"focus_block"|"unknown",
  "title": string?,
  "attendees": string[],
  "durationMinutes": number?,
  "date": string?,
  "time": string?,
  "startTime": ISO8601 datetime string?,
  "endTime": ISO8601 datetime string?,
  "confidence": number 0-1,
  "notes": string?
}
Resolve relative dates using the provided "now" and timezone.
If time is missing for schedule, omit startTime/endTime but keep durationMinutes.
Attendees should be names or emails mentioned.`;

function regexFallback(text: string, timezone: string): ParsedIntent {
  const lower = text.toLowerCase();
  let intent: ParsedIntent["intent"] = "unknown";
  if (/focus|block.*(hour|time)|deep work|do not disturb|dnd/.test(lower))
    intent = "focus_block";
  else if (/reschedule|move|push/.test(lower)) intent = "reschedule";
  else if (/cancel|delete|remove meeting/.test(lower)) intent = "cancel";
  else if (/available|free|schedule look|what.?s my/.test(lower))
    intent = "check_availability";
  else if (/schedule|book|meet|sync|call|standup/.test(lower))
    intent = "schedule";

  const durationMatch = lower.match(
    /(\d+)\s*(?:hours?|hrs?|h)\b|(\d+)\s*(?:mins?|minutes)\b/,
  );
  let durationMinutes = 30;
  if (durationMatch?.[1]) durationMinutes = Number(durationMatch[1]) * 60;
  else if (durationMatch?.[2]) durationMinutes = Number(durationMatch[2]);
  else if (/1-hour|one hour|an hour/.test(lower)) durationMinutes = 60;

  const withMatch = text.match(/with\s+([A-Za-z0-9@._,\s]+?)(?:\s+(?:next|tomorrow|on|at|for)|$)/i);
  const attendees = withMatch
    ? withMatch[1]
        .split(/,| and /i)
        .map((s) => s.trim())
        .filter(Boolean)
    : [];

  const now = new Date();
  const zonedNow = toZonedTime(now, timezone);
  let day = startOfDay(zonedNow);

  if (/tomorrow/.test(lower)) day = addDays(day, 1);
  else if (/next\s+monday/.test(lower)) day = nextDay(day, 1);
  else if (/next\s+tuesday/.test(lower)) day = nextDay(day, 2);
  else if (/next\s+wednesday/.test(lower)) day = nextDay(day, 3);
  else if (/next\s+thursday/.test(lower)) day = nextDay(day, 4);
  else if (/next\s+friday/.test(lower)) day = nextDay(day, 5);
  else if (/monday/.test(lower)) day = nextDay(addDays(day, -1), 1);
  else if (/tuesday/.test(lower)) day = nextDay(addDays(day, -1), 2);
  else if (/wednesday/.test(lower)) day = nextDay(addDays(day, -1), 3);
  else if (/thursday/.test(lower)) day = nextDay(addDays(day, -1), 4);
  else if (/friday/.test(lower)) day = nextDay(addDays(day, -1), 5);

  const timeMatch =
    lower.match(/\bat\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b/) ??
    lower.match(/\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b/);
  let startTime: string | undefined;
  let endTime: string | undefined;
  if (timeMatch) {
    let hour = Number(timeMatch[1]);
    const minute = Number(timeMatch[2] ?? 0);
    const mer = timeMatch[3];
    if (mer === "pm" && hour < 12) hour += 12;
    if (mer === "am" && hour === 12) hour = 0;
    if (!mer && hour <= 7) hour += 12; // bare "at 2" → 2pm heuristic for meetings
    const local = setMinutes(setHours(day, hour), minute);
    const start = fromZonedTime(local, timezone);
    const end = addMinutes(start, durationMinutes);
    startTime = start.toISOString();
    endTime = end.toISOString();
  }

  const title =
    intent === "focus_block"
      ? text.match(/for\s+(.+)$/i)?.[1]?.trim() || "Focus Block"
      : attendees.length
        ? `Meeting with ${attendees.join(", ")}`
        : "Meeting";

  return {
    intent,
    title,
    attendees,
    durationMinutes,
    startTime,
    endTime,
    confidence: intent === "unknown" ? 0.3 : 0.65,
    notes: "Parsed with regex fallback",
  };
}

export async function parseSchedulingRequest(
  text: string,
  timezone = "UTC",
): Promise<ParsedIntent> {
  if (!anthropicConfigured()) {
    return regexFallback(text, timezone);
  }

  try {
    const client = new Anthropic({ apiKey: env.anthropicApiKey });
    const message = await client.messages.create({
      model: "claude-3-5-sonnet-latest",
      max_tokens: 800,
      system: SYSTEM,
      messages: [
        {
          role: "user",
          content: JSON.stringify({
            text,
            timezone,
            now: new Date().toISOString(),
          }),
        },
      ],
    });

    const block = message.content.find((c) => c.type === "text");
    if (!block || block.type !== "text") {
      return regexFallback(text, timezone);
    }

    const raw = block.text.trim();
    const jsonStart = raw.indexOf("{");
    const jsonEnd = raw.lastIndexOf("}");
    const json = raw.slice(jsonStart, jsonEnd + 1);
    const parsed = parsedIntentSchema.safeParse(JSON.parse(json));
    if (!parsed.success) {
      return regexFallback(text, timezone);
    }
    return parsed.data;
  } catch {
    return regexFallback(text, timezone);
  }
}
