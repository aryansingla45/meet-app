# Meet mobile (Expo)

MVP: demo auth, calendar list, NL schedule. Voice/notes/bots are web-first for now.

## Run

```bash
# terminal 1
pnpm dev:api

# terminal 2
pnpm --filter @meet/mobile dev
# or: pnpm dev:mobile
```

Then press `a` (Android) / `i` (iOS simulator) / scan QR with Expo Go.

## API URL

Default: `http://localhost:3001` (simulators).

Physical device:

```bash
# Windows PowerShell
$env:EXPO_PUBLIC_API_URL="http://YOUR_LAN_IP:3001"
pnpm --filter @meet/mobile dev
```

## Auth

Uses `POST /api/v1/auth/dev-login` and stores the JWT in SecureStore for Bearer auth.

Email/password and OAuth work against the same API (`/auth/register`, `/auth/login`, Google/Microsoft) if you wire those screens later — backend already supports them.
