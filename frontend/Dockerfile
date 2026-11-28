# NoctisGuard frontend: Vite/React build served by nginx, which also forwards /api, /ws and /dev to the backend.
# Build from the repository root (the build reads ../contracts for layouts and mock fixtures):
#   docker build -f frontend/Dockerfile -t noctisguard-frontend .
FROM node:22-alpine AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json frontend/
RUN npm --prefix frontend ci --no-audit --no-fund
COPY contracts/ contracts/
COPY frontend/ frontend/
RUN npm --prefix frontend run build

FROM nginx:1.27-alpine
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/frontend/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=3s --retries=5 CMD wget -qO- http://127.0.0.1/ >/dev/null || exit 1
