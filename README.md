# Tavola

Everything worth bringing to the table.

Tavola is a self-hosted cookbook for recipes you write, find and make your own. One Docker
container stores the recipes and serves the web app to every device on your network.

The project is built in phases. So far it contains the foundation: the API skeleton, the branded
web shell, the container image and the automated builds.

## Run it

```sh
docker compose up -d
```

Then open <http://localhost:8080>. Recipes and images will live in the `tavola-data` volume,
mounted at `/data` in the container.

Images are published to `ghcr.io/pusta/tavola_recipes`. `latest` follows the `main` branch, and
version tags such as `v1.2.3` publish `1.2.3` and `1.2`. To build from source instead, run
`docker compose up -d --build`.

## Layout

| Path | Contents |
| --- | --- |
| `backend/` | Python API (FastAPI). Serves `/api/v1` and, in the container, the built web app. |
| `web/` | React and TypeScript web app (Vite). Brand assets live in `web/public/brand`, `web/src/icons` and `web/src/styles/tavola.css`. |
| `Dockerfile` | Builds the web app, then packages it with the API into one image. |
| `.github/workflows/` | Tests on every pull request, and image builds published from `main` and version tags. |

Every client, including the web app, talks to the versioned REST API under `/api/v1`. Interactive
API documentation is at `/api/docs`.

## Develop

API, on port 8000:

```sh
cd backend
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/uvicorn tavola.main:app --reload --port 8000
.venv/bin/pytest
```

Web app, on port 5173 with `/api` proxied to the API:

```sh
cd web
npm install
npm run dev
```

## Configuration

| Variable | Default in the image | Purpose |
| --- | --- | --- |
| `TAVOLA_DATA_DIR` | `/data` | Where the database and archived images are stored. |
| `TAVOLA_STATIC_DIR` | `/app/static` | The built web app to serve. Leave unset to run the API alone. |

## License

[AGPL-3.0](LICENSE)
