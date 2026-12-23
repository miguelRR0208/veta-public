# VETA · imagen de Node para la SPA (ADR-003, ADR-022): desarrollo con Vite y compilación.
# Node 26 ya no trae corepack: pnpm se instala con su versión fija.
FROM node:26.13.0-trixie-slim@sha256:e4db4c914bf8ad241bd24804fc25d272d89bad97e68cdc8a1414862790a02c39
RUN npm install -g pnpm@12.16.1 && npm cache clean --force
WORKDIR /frontend
USER node
