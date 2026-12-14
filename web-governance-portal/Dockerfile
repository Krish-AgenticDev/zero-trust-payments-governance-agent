FROM node:22-alpine AS deps
WORKDIR /portal
COPY package.json ./
RUN npm install

FROM node:22-alpine AS builder
WORKDIR /portal
COPY --from=deps /portal/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine AS runner
WORKDIR /portal
ENV NODE_ENV=production
COPY --from=builder /portal/.next/standalone ./
COPY --from=builder /portal/.next/static ./.next/static
EXPOSE 3000
CMD ["node", "server.js"]
