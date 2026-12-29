# Step 1: turn the TypeScript into plain files.
FROM node:26-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# Step 2: keep only those files, served by nginx.
FROM nginx:1.30-alpine
# Install security fixes that are newer than the base image. Then let nginx run without root
# rights: it needs a process ID file and a cache folder that its own user can write to.
RUN apk upgrade --no-cache \
    && sed -i 's|^pid .*|pid /tmp/nginx.pid;|' /etc/nginx/nginx.conf \
    && chown -R nginx /var/cache/nginx
USER nginx
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
