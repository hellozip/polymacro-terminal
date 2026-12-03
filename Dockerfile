# Multi-stage production Dockerfile for Render (Node.js 22 + Python 3 stdlib collector)

FROM node:22-slim AS builder
WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY next.config.ts tsconfig.json tailwind.config.ts postcss.config.mjs ./
COPY src ./src
COPY collector ./collector
COPY data ./data

ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-slim AS runner
WORKDIR /app

# Python 3 stdlib is all collector/collect.py needs (zero pip dependencies)
RUN apt-get update \
  && apt-get install -y --no-install-recommends python3 ca-certificates \
  && rm -rf /var/lib/apt/lists/*

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV HOSTNAME=0.0.0.0
ENV PORT=10000
ENV PYTHONIOENCODING=utf-8
ENV AUTO_REFRESH_MINUTES=10
ENV REFRESH_COOLDOWN_SECONDS=180

# Copy Next.js standalone server + static assets + collector + seed snapshot
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/collector ./collector
COPY --from=builder /app/data ./data
RUN chmod -R a+rwX /app/data

EXPOSE 10000

CMD ["node", "server.js"]
