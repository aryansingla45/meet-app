import { google } from "googleapis";
import { env, googleConfigured } from "../../config/env.js";

const SCOPES = [
  "openid",
  "email",
  "profile",
  "https://www.googleapis.com/auth/calendar",
  "https://www.googleapis.com/auth/calendar.events",
];

export function createOAuthClient(redirectUri = env.googleRedirectUri) {
  if (!googleConfigured()) {
    throw new Error("Google OAuth is not configured");
  }
  return new google.auth.OAuth2(
    env.googleClientId,
    env.googleClientSecret,
    redirectUri,
  );
}

export function getGoogleAuthUrl(state?: string) {
  const client = createOAuthClient();
  return client.generateAuthUrl({
    access_type: "offline",
    prompt: "consent",
    scope: SCOPES,
    state,
  });
}

export async function exchangeCode(code: string) {
  const client = createOAuthClient();
  const { tokens } = await client.getToken(code);
  client.setCredentials(tokens);
  return { client, tokens };
}

export function clientFromTokens(tokens: {
  access_token?: string | null;
  refresh_token?: string | null;
  expiry_date?: number | null;
}) {
  const client = createOAuthClient();
  client.setCredentials(tokens);
  return client;
}

export { SCOPES };
