# Assistant Cloud React UI

The demo UI uses the existing FastAPI service for chat, tenant-specific history, record deletion, daily quotas and access checks.

## Local development

Use Node.js 22.12 or newer. With Ollama and the API running, start Vite from this directory.

```sh
npm ci
npm run dev
```

Open [localhost:5174](http://127.0.0.1:5174). Vite proxies API calls to `http://127.0.0.1:8086`. Set `API_URL` before starting Vite if your API runs on a different address.

```sh
npm run build
npm run lint
```

For a Docker build of the UI and API together, see the [project README](../README.md#react-interface).
