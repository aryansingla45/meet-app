import path from "node:path";
import { fileURLToPath } from "node:url";
import dotenv from "dotenv";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
dotenv.config({ path: path.resolve(__dirname, "../../../../.env") });

export const env = {
  nodeEnv: process.env.NODE_ENV ?? "development",
  port: Number(process.env.API_PORT ?? 3001),
  apiUrl: process.env.API_URL ?? "http://localhost:3001",
  webUrl: process.env.WEB_URL ?? "http://localhost:5173",
  databaseUrl: process.env.DATABASE_URL ?? "",
  redisUrl: process.env.REDIS_URL ?? "redis://localhost:6381",
  jwtSecret: process.env.JWT_SECRET ?? "dev-secret-change-me",
  googleClientId: process.env.GOOGLE_CLIENT_ID ?? "",
  googleClientSecret: process.env.GOOGLE_CLIENT_SECRET ?? "",
  googleRedirectUri:
    process.env.GOOGLE_REDIRECT_URI ??
    "http://localhost:3001/api/v1/auth/google/callback",
  microsoftClientId: process.env.MICROSOFT_CLIENT_ID ?? "",
  microsoftClientSecret: process.env.MICROSOFT_CLIENT_SECRET ?? "",
  microsoftRedirectUri:
    process.env.MICROSOFT_REDIRECT_URI ??
    "http://localhost:3001/api/v1/auth/microsoft/callback",
  microsoftTenant: process.env.MICROSOFT_TENANT ?? "common",
  anthropicApiKey: process.env.ANTHROPIC_API_KEY ?? "",
  openaiApiKey: process.env.OPENAI_API_KEY ?? "",
  elevenLabsApiKey: process.env.ELEVENLABS_API_KEY ?? "",
  elevenLabsVoiceId: process.env.ELEVENLABS_VOICE_ID ?? "21m00Tcm4TlvDq8ikWAM",
  slackSigningSecret: process.env.SLACK_SIGNING_SECRET ?? "",
  slackBotToken: process.env.SLACK_BOT_TOKEN ?? "",
  tokenEncryptionKey:
    process.env.TOKEN_ENCRYPTION_KEY ?? "0123456789abcdef0123456789abcdef",
  runWorkers: (process.env.RUN_WORKERS ?? "true").toLowerCase() !== "false",
};

export function assertEnv() {
  if (!env.databaseUrl) {
    throw new Error("DATABASE_URL is required");
  }
}

export function googleConfigured() {
  return Boolean(env.googleClientId && env.googleClientSecret);
}

export function microsoftConfigured() {
  return Boolean(env.microsoftClientId && env.microsoftClientSecret);
}

export function anthropicConfigured() {
  return Boolean(env.anthropicApiKey);
}

export function openaiConfigured() {
  return Boolean(env.openaiApiKey);
}

export function elevenLabsConfigured() {
  return Boolean(env.elevenLabsApiKey);
}

export function slackConfigured() {
  return Boolean(env.slackSigningSecret && env.slackBotToken);
}
