# Meet mobile (Expo)

## Run

```bash
# terminal 1
pnpm dev:api

# terminal 2
pnpm --filter @meet/mobile dev
```

Then press `a` (Android) / `i` (iOS simulator) / scan QR with Expo Go.

## API URL

Default: `http://localhost:3001` (simulators).

Physical device:

```bash
set EXPO_PUBLIC_API_URL=http://YOUR_LAN_IP:3001
pnpm --filter @meet/mobile dev
```

## Auth

Uses `POST /api/v1/auth/dev-login` and stores the JWT in SecureStore for Bearer auth.
