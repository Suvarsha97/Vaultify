# Vaultify web app image: build the React app with Node, then serve the files with nginx.

# ---- Stage 1: build ----
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# The address the BROWSER uses to reach the API (baked into the built files).
ARG VITE_API_BASE_URL=http://localhost:8000
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

# ---- Stage 2: serve ----
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
# The browser may only call the API it was built for (Content-Security-Policy connect-src).
ARG VITE_API_BASE_URL=http://localhost:8000
RUN sed -i "s#http://localhost:8000#${VITE_API_BASE_URL}#" /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80