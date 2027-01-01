# Tavola

Everything worth bringing to the table.

Tavola is a self-hosted cookbook for recipes you write, find and make your own. One Docker
container stores the recipes and serves the web app to every device on your network.

The project is built in phases. So far you can sign in, browse and search the cookbook, tag
recipes, import them from a link or a Mealie backup, keep a photo with each, and write, edit and
delete recipes. Favorites, collections and an installable app come next.

## Run it

```sh
docker compose up -d
```

Then open <http://localhost:8080>. Recipes are stored in `tavola.db` and photos in `photos/`, both in the `tavola-data` volume,
mounted at `/data` in the container. The database is created on first start and upgraded
automatically when you update the image. If you mount a host folder at `/data` instead, make it
writable by user ID 1000.

Images are published to `ghcr.io/pusta/tavola_recipes`. `latest` follows the `main` branch, and
each release publishes its version, so release `v0.7.0` is also available as `0.7.0` and `0.7`.
[CHANGELOG.md](CHANGELOG.md) lists what each version added. To build from source instead, run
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

## Importing from a link

Paste the address of a recipe page and Tavola reads the recipe from it, then shows it for review
before anything is saved. It works on sites that publish their recipes in the standard
[schema.org](https://schema.org/Recipe) format, and on the few hundred sites the
[recipe-scrapers](https://github.com/hhursev/recipe-scrapers) library knows individually.

Tavola fetches the page itself, identifying itself honestly as `Tavola`. Sites behind a paywall or
strict bot protection will refuse it; those recipes have to be entered by hand. The server needs
outbound internet access for imports, and it refuses links that point at private or local
addresses.

## Search and tags

The search box on My recipes looks through titles, descriptions, authors, source sites,
ingredients and tags. A recipe must contain every word you type; case and accents are ignored, so
"ragu" finds "Ragù". Recipes with the words in their title are listed first.

Tags are made by typing them in the recipe editor and disappear when no recipe uses them. Filter
the cookbook by one or more tags with the Tags button, or select a tag on a recipe page to see
everything that shares it. The search and filters are kept in the page address, so a filtered view
can be bookmarked.

## Photos

Each recipe can have one photo. Importing from a link downloads the page's photo when you save, so
it stays in your cookbook even if the original site changes. You can also choose a photo from your
device in the editor (JPEG, PNG, WebP or GIF, up to 20 MB).

Photos live in `/data/photos`, beside the database. Tavola keeps the file as it arrived, a version
sized for screens, and a small 4:3 crop for the cookbook's cards. The recipe page shows the photo
in the same 4:3 frame, cropped around its middle; select it to open the whole picture. Back up the whole `/data` volume
to keep recipes and photos together.

## Importing from another app

Tavola can bring over a whole cookbook from [Mealie](https://mealie.io). In Mealie, create and
download a backup under Settings, Backups, then upload the `.zip` from "Import from link", "Import a
Mealie backup". Titles, descriptions, recipe notes, sources, yields, times, ingredients, steps and
photos are imported, and each recipe keeps the date it was added. Mealie's tags and categories
both become tags. Ratings and favorites are not imported yet. Recipes already in the cookbook are
skipped, so a backup can be imported again later without creating copies; a recipe imported
earlier without its photo or tags is given them. Only recipes are read from the backup; its users and settings are
ignored.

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
npm test
```

## Configuration

| Variable | Default in the image | Purpose |
| --- | --- | --- |
| `TAVOLA_DATA_DIR` | `/data` | Where the database and archived images are stored. Defaults to `./data` outside the image. |
| `TAVOLA_STATIC_DIR` | `/app/static` | The built web app to serve. Leave unset to run the API alone. |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Address of your reverse proxy, if you use one for HTTPS. Tavola then knows the connection is secure and restricts the login cookie to HTTPS. |

## License

[AGPL-3.0](LICENSE)

### Releasing

Each milestone sets its version in `backend/pyproject.toml`, `web/package.json` and
`web/package-lock.json`, and adds a section at the top of `CHANGELOG.md`; a test fails if they
disagree. After the milestone is merged, publish a GitHub release from `main` with the tag
`v` plus that version, such as `v0.7.0`. The tag builds and publishes the versioned image, and
the build stops if the tag and the version in the code differ.
