import { env, microsoftConfigured } from "../../config/env.js";
import { AppError } from "../../middleware/error.js";

const SCOPES = [
  "openid",
  "profile",
  "email",
  "offline_access",
  "Calendars.ReadWrite",
  "User.Read",
].join(" ");

function authority() {
  return `https://login.microsoftonline.com/${env.microsoftTenant}`;
}

export function getMicrosoftAuthUrl(state = "login") {
  if (!microsoftConfigured()) {
    throw new AppError(
      503,
      "microsoft_not_configured",
      "Set MICROSOFT_CLIENT_ID and MICROSOFT_CLIENT_SECRET",
    );
  }
  const params = new URLSearchParams({
    client_id: env.microsoftClientId,
    response_type: "code",
    redirect_uri: env.microsoftRedirectUri,
    response_mode: "query",
    scope: SCOPES,
    state,
  });
  return `${authority()}/oauth2/v2.0/authorize?${params.toString()}`;
}

export async function exchangeMicrosoftCode(code: string) {
  const body = new URLSearchParams({
    client_id: env.microsoftClientId,
    client_secret: env.microsoftClientSecret,
    code,
    redirect_uri: env.microsoftRedirectUri,
    grant_type: "authorization_code",
    scope: SCOPES,
  });

  const res = await fetch(`${authority()}/oauth2/v2.0/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });

  if (!res.ok) {
    const text = await res.text();
    throw new AppError(400, "oauth_error", "Microsoft token exchange failed", {
      text,
    });
  }

  return res.json() as Promise<{
    access_token: string;
    refresh_token?: string;
    expires_in: number;
    id_token?: string;
  }>;
}

export async function refreshMicrosoftToken(refreshToken: string) {
  const body = new URLSearchParams({
    client_id: env.microsoftClientId,
    client_secret: env.microsoftClientSecret,
    refresh_token: refreshToken,
    grant_type: "refresh_token",
    scope: SCOPES,
  });

  const res = await fetch(`${authority()}/oauth2/v2.0/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });

  if (!res.ok) {
    throw new AppError(401, "oauth_error", "Microsoft token refresh failed");
  }

  return res.json() as Promise<{
    access_token: string;
    refresh_token?: string;
    expires_in: number;
  }>;
}

export async function fetchMicrosoftProfile(accessToken: string) {
  const res = await fetch("https://graph.microsoft.com/v1.0/me", {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!res.ok) {
    throw new AppError(400, "graph_error", "Failed to fetch Microsoft profile");
  }
  return res.json() as Promise<{
    id: string;
    displayName?: string;
    mail?: string;
    userPrincipalName?: string;
  }>;
}

export { SCOPES };
