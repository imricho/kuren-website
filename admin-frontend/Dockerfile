# Development image: runs the Vite dev server with hot reload.
# (A production build will be served as static files by Nginx later.)
FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY . .

EXPOSE 5174
CMD ["npm", "run", "dev"]
