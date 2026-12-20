# Image for the web front: builds the frontend and serves it with nginx, which also forwards
# /api to the backend API container. Build from frontend/: docker build -t openscore-ai-web frontend

# Step 1: build the static files.
FROM node:22-alpine AS build
WORKDIR /srv/frontend
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# Step 2: serve them. The unprivileged nginx image runs as a normal user and listens on 8080.
FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --chmod=755 nginx/set-request-size-limit.sh /docker-entrypoint.d/15-set-request-size-limit.sh
COPY --from=build /srv/frontend/dist /usr/share/nginx/html
EXPOSE 8080
