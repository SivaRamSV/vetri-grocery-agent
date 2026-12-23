FROM node:22-slim AS screens
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run typecheck && npm run build

FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src/ src/
COPY --from=screens /app/src/vetri/static/ src/vetri/static/
RUN pip install --no-cache-dir ".[postgres]" && useradd --create-home vetri
USER vetri
EXPOSE 8000
CMD ["vetri", "serve", "--host", "0.0.0.0", "--no-worker"]
