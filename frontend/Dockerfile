# ─────────────────────────────────────────────────────────────
# STARK — Dashboard image (Next.js 15, standalone output)
# ─────────────────────────────────────────────────────────────
FROM node:20-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install

FROM node:20-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
# NOTE: no `COPY .../public ./public` — this project has no public/ directory
# (no static assets). Next.js does not require one; the standalone server runs
# fine without it. Re-add the copy if a public/ folder with assets is introduced.
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
EXPOSE 3000
CMD ["node", "server.js"]
