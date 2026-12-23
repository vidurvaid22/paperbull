# PaperBull frontend

React, TypeScript, Vite, Recharts and Lucide interface for the PaperBull API.

Run the backend from the repository root with `bash scripts/start-backend.sh`. Then:

```sh
npm ci
npm run dev
```

Vite opens the local browser and proxies `/api` and `/health` to port 8001. Search to view a historical chart; separately select Research to request analysis. The paper ledger and watchlist require the API and configured PostgreSQL storage.

```sh
npm run build
```

For an isolated containerized version, use `docker compose up -d --build` from the repository root. See the [main README](../README.md) for all prerequisites and the required first model pull.
