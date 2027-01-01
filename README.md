# Tavola

Everything worth bringing to the table.

Tavola is a self-hosted cookbook for recipes you write, find and make your own. One Docker
container stores the recipes and serves the web app to every device on your network.

The project is built in phases. So far it contains the foundation (branded web shell, container
image, automated builds), the recipe store (a database and an API to create, read, update and
delete recipes) and household accounts. The web screens for recipes and importing from a link come
next.

## Run it

```sh
docker compose up -d
```

Then open <http://localhost:8080>. Recipes are stored in `tavola.db` in the `tavola-data` volume,
mounted at `/data` in the container. The database is created on first start and upgraded
automatically when you update the image. If you mount a host folder at `/data` instead, make it
writable by user ID 1000.

Images are published to `ghcr.io/pusta/tavola_recipes`. `latest` follows the `main` branch, and
version tags such as `v1.2.3` publish `1.2.3` and `1.2`. To build from source instead, run
`docker compose up -d --build`.

## Accounts

The first time you open Tavola it asks you to create an account. That account is the admin, so set
it up before making the server reachable by anyone else. Everyone in the household gets their own
login and shares the one cookbook.

There is no screen for managing members yet. Until there is, an admin can add people, remove them
and reset passwords from the interactive API page at `/api/docs` (sign in to the web app first,
in the same browser).

Sessions end after 30 days without use. Ten wrong passwords for one username lock sign-in for that
username for 15 minutes.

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
.venv/bin/uvicorn tavola.main:create_app --factory --reload --port 8000
.venv/bin/pytest
```

The development database is `backend/data/tavola.db`. After changing `tavola/models.py`, write the
matching migration with `.venv/bin/alembic revision --autogenerate -m "what changed"` and review
the file it creates in `tavola/migrations/versions`. A test fails if the models and migrations
disagree.

Web app, on port 5173 with `/api` proxied to the API:

```sh
cd web
npm install
npm run dev
```

## Configuration

| Variable | Default in the image | Purpose |
| --- | --- | --- |
| `TAVOLA_DATA_DIR` | `/data` | Where the database and archived images are stored. Defaults to `./data` outside the image. |
| `TAVOLA_STATIC_DIR` | `/app/static` | The built web app to serve. Leave unset to run the API alone. |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Address of your reverse proxy, if you use one for HTTPS. Tavola then knows the connection is secure and restricts the login cookie to HTTPS. |

## License

[AGPL-3.0](LICENSE)
