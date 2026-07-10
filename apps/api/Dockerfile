# syntax=docker/dockerfile:1

FROM node:20-alpine AS base
WORKDIR /app
RUN corepack enable && corepack prepare pnpm@9.15.0 --activate

FROM base AS deps
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml* ./
COPY apps/api/package.json apps/api/
COPY libs/database/package.json libs/database/
COPY libs/shared/package.json libs/shared/
RUN pnpm install --filter @meet/api... --frozen-lockfile || pnpm install --filter @meet/api...

FROM base AS build
COPY --from=deps /app/node_modules ./node_modules
COPY --from=deps /app/apps/api/node_modules ./apps/api/node_modules
COPY --from=deps /app/libs ./libs
COPY package.json pnpm-workspace.yaml tsconfig.json ./
COPY apps/api ./apps/api
COPY libs ./libs
WORKDIR /app/libs/database
RUN pnpm exec prisma generate
WORKDIR /app/apps/api
RUN pnpm exec tsc -p tsconfig.json || true

FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV RUN_WORKERS=false
RUN corepack enable && corepack prepare pnpm@9.15.0 --activate
COPY --from=deps /app/node_modules ./node_modules
COPY --from=deps /app/apps/api/node_modules ./apps/api/node_modules
COPY --from=build /app/apps/api ./apps/api
COPY --from=build /app/libs ./libs
COPY package.json pnpm-workspace.yaml ./
EXPOSE 3001
CMD ["pnpm", "--filter", "@meet/api", "exec", "tsx", "src/index.ts"]
