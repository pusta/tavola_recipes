import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from photo_helpers import picture

from tavola.mealie import NotABackup, _minutes_from_text, _quantity, read_backup

RAGU_ID = "11111111-1111-4111-8111-111111111111"
TOAST_ID = "22222222-2222-4222-8222-222222222222"


def database() -> dict:
    """A small backup in the shape Mealie 3 writes: one list of rows per database table."""
    return {
        "recipes": [
            {
                "id": RAGU_ID,
                "name": "Sunday ragù",
                "description": "Low and slow.",
                "org_url": "https://www.example.com/recipes/ragu/",
                "recipe_servings": 6.0,
                "recipe_yield_quantity": 0.0,
                "recipe_yield": "",
                "prep_time_seconds": 1200,
                "perform_time_seconds": 10800,
                "total_time_seconds": 12000,
                "total_time": None,
                "created_at": "2025-03-22T13:20:33.517169",
            },
            {
                "id": TOAST_ID,
                "name": "  Toast ",
                "description": None,
                "org_url": None,
                "recipe_servings": 0.0,
                "recipe_yield_quantity": 12.0,
                "recipe_yield": "Slices",
                "total_time": "1 Hr 15 Mins",
                "prep_time": "35 to 40 mins",
                "created_at": "2026-06-28T12:56:41.561685",
            },
        ],
        "recipes_ingredients": [
            # Stored out of order, as rows in a table can be.
            {
                "recipe_id": RAGU_ID,
                "position": 2,
                "title": "To serve:",
                "note": "1 lb tagliatelle",
                "quantity": 0.0,
            },
            {
                "recipe_id": RAGU_ID,
                "position": 0,
                "title": "For the sauce",
                "quantity": 2.0,
                "unit_id": "u-tbsp",
                "food_id": "f-oil",
                "note": "extra virgin",
                "original_text": "2 tbsp  extra virgin olive oil",
            },
            {
                "recipe_id": RAGU_ID,
                "position": 1,
                "title": "",
                "quantity": 1.5,
                "unit_id": "u-pound",
                "food_id": "f-beef",
                "note": "",
                "original_text": None,
            },
            {
                "recipe_id": TOAST_ID,
                "position": 0,
                "title": "Ingredients",
                "quantity": 2.0,
                "unit_id": None,
                "food_id": "f-bread",
                "note": "thick",
                "original_text": None,
            },
            {"recipe_id": TOAST_ID, "position": 1, "title": None, "quantity": 0.0, "note": None},
        ],
        "recipe_instructions": [
            {"recipe_id": RAGU_ID, "position": 0, "title": "", "text": "Brown the beef.\nDrain."},
            {"recipe_id": RAGU_ID, "position": 1, "title": "Finish", "text": "Toss with pasta."},
            {"recipe_id": TOAST_ID, "position": 0, "title": "Instructions", "text": "Toast it."},
        ],
        "notes": [
            {"recipe_id": RAGU_ID, "title": "Make ahead", "text": "Freezes well."},
            {"recipe_id": RAGU_ID, "title": "", "text": "Use a heavy pot."},
        ],
        "ingredient_units": [
            {
                "id": "u-tbsp",
                "name": "tablespoon",
                "plural_name": None,
                "abbreviation": "",
                "use_abbreviation": False,
            },
            {
                "id": "u-pound",
                "name": "pound",
                "plural_name": "pounds",
                "abbreviation": "lb",
                "use_abbreviation": False,
            },
        ],
        "ingredient_foods": [
            {"id": "f-oil", "name": "olive oil"},
            {"id": "f-beef", "name": "ground beef"},
            {"id": "f-bread", "name": "bread"},
        ],
        "categories": [{"id": "c-dinner", "name": "Dinner"}],
        "tags": [{"id": "t-italian", "name": "Italian"}, {"id": "t-sunday", "name": " Sunday "}],
        "recipes_to_categories": [{"recipe_id": RAGU_ID, "category_id": "c-dinner"}],
        "recipes_to_tags": [
            {"recipe_id": RAGU_ID, "tag_id": "t-italian"},
            {"recipe_id": RAGU_ID, "tag_id": "t-sunday"},
            {"recipe_id": RAGU_ID, "tag_id": "t-italian"},
            {"recipe_id": RAGU_ID, "tag_id": "t-deleted"},
        ],
        "users": [{"id": "u1", "password": "secret-hash"}],
    }


def backup(
    data: object | None = None, member: str = "database.json", photos: dict | None = None
) -> io.BytesIO:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(member, json.dumps(database() if data is None else data))
        archive.writestr("data/.secret", "not-for-import")
        for recipe_id, photo in (photos or {}).items():
            archive.writestr(f"data/recipes/{recipe_id}/images/original.webp", photo)
            # Mealie's own thumbnails and timeline pictures, which are not the recipe's photo.
            archive.writestr(f"data/recipes/{recipe_id}/images/min-original.webp", b"thumb")
            archive.writestr(
                f"data/recipes/{recipe_id}/images/timeline/abc/original.webp", b"timeline"
            )
    buffer.seek(0)
    return buffer


def summary(**counts: int) -> dict:
    """What the import reports, with everything not named being zero."""
    blank = {"imported": 0, "already_saved": 0, "photos_added": 0, "tags_added": 0, "failed": []}
    return {**blank, **counts}


def upload(client: TestClient, file: io.BytesIO):
    return client.post(
        "/api/v1/imports/mealie", files={"file": ("backup.zip", file, "application/zip")}
    )


# Reading the backup


def test_reads_a_recipe_with_its_sections_times_and_notes():
    ragu, _ = read_backup(backup())
    assert ragu.origin == f"mealie:{RAGU_ID}"
    assert ragu.created_at.isoformat() == "2025-03-22T13:20:33.517169+00:00"
    assert ragu.recipe.model_dump() == {
        "title": "Sunday ragù",
        # Recipe notes follow the description, since there is nowhere else for them yet.
        "description": "Low and slow.\n\nMake ahead: Freezes well.\n\nUse a heavy pot.",
        "source_url": "https://www.example.com/recipes/ragu/",
        "author": None,
        "recipe_yield": None,
        "servings": 6,
        "prep_minutes": 20,
        "cook_minutes": 180,
        "total_minutes": 200,
        "ingredients": [
            # The author's own wording wins over Mealie's parsed quantity, unit and food.
            {"section": "For the sauce", "text": "2 tbsp extra virgin olive oil"},
            # Without it, the line is rebuilt from the parsed pieces.
            {"section": "For the sauce", "text": "1 1/2 pounds ground beef"},
            {"section": "To serve", "text": "1 lb tagliatelle"},
        ],
        "steps": [
            {"section": None, "text": "Brown the beef. Drain."},
            {"section": "Finish", "text": "Toss with pasta."},
        ],
        "photo_url": None,
        # Mealie's categories and tags both become tags.
        "tags": ["Dinner", "Italian", "Sunday"],
    }


def test_reads_yields_written_times_and_drops_redundant_headings():
    _, toast = read_backup(backup())
    recipe = toast.recipe
    assert recipe.title == "Toast"
    assert recipe.recipe_yield == "12 Slices" and recipe.servings is None
    assert recipe.total_minutes == 75
    # A range isn't one number, so it stays blank rather than being guessed.
    assert recipe.prep_minutes is None
    # "Ingredients" and "Instructions" as the only heading say nothing, and the empty row is gone.
    assert recipe.model_dump()["ingredients"] == [{"section": None, "text": "2 bread, thick"}]
    assert recipe.model_dump()["steps"] == [{"section": None, "text": "Toast it."}]


@pytest.mark.parametrize(
    ("text", "minutes"),
    [
        ("2 hours 5 minutes", 125),
        ("1¾ hours", 105),
        ("1 1/4 hours", 75),
        ("1 Hr 15 Mins", 75),
        ("3 hrs", 180),
        ("45 minutes", 45),
        ("3:55", 235),
        ("1 day", 1440),
        ("35 to 40 mins", None),
        ("9-11 Minutes", None),
        ("1½ hours, plus 15 minutes cooling", 105),
        ("overnight", None),
        ("", None),
        (None, None),
    ],
)
def test_times_written_as_text(text, minutes):
    assert _minutes_from_text(text) == minutes


@pytest.mark.parametrize(
    ("value", "text"),
    [(2.0, "2"), (0.5, "1/2"), (1.75, "1 3/4"), (0.333, "1/3"), (397.0, "397"), (2.45, "2.45")],
)
def test_quantities_are_written_as_a_cook_would(value, text):
    assert _quantity(value) == text


def test_a_recipe_that_cannot_be_converted_is_reported_not_fatal():
    data = database()
    data["recipes"][1]["org_url"] = "https://example.com/" + "x" * 3000
    data["recipes_ingredients"] += [
        {"recipe_id": TOAST_ID, "position": n, "note": f"item {n}"} for n in range(2, 700)
    ]
    data["recipes"].append({"id": "3", "name": "", "created_at": "garbage"})
    ragu, toast, untitled = read_backup(backup(data))
    assert ragu.recipe is not None
    # Overlong values are trimmed or dropped rather than failing the recipe.
    assert toast.recipe.source_url is None and len(toast.recipe.ingredients) == 500
    assert untitled.recipe.title == "Untitled recipe" and untitled.created_at is None


@pytest.mark.parametrize(
    "file",
    [
        io.BytesIO(b"this is not a zip file"),
        io.BytesIO(b""),
        backup(member="something-else.json"),
        backup(data=["not", "a", "database"]),
        backup(data={"recipes": "nope"}),
    ],
)
def test_other_files_are_refused(file):
    with pytest.raises(NotABackup):
        list(read_backup(file))


def test_an_oversized_database_is_refused(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("tavola.mealie.MAX_DATABASE_BYTES", 100)
    with pytest.raises(NotABackup):
        list(read_backup(backup()))


# The endpoint


def test_upload_adds_the_recipes_to_the_cookbook(client: TestClient):
    response = upload(client, backup())
    assert response.status_code == 200
    assert response.json() == summary(imported=2, already_saved=0, photos_added=0)
    page = client.get("/api/v1/recipes").json()
    # Newest first by the date each was added in Mealie, not by when the import ran.
    assert [item["title"] for item in page["items"]] == ["Toast", "Sunday ragù"]
    assert page["items"][1]["created_at"].startswith("2025-03-22T13:20:33")
    ragu = client.get(f"/api/v1/recipes/{page['items'][1]['id']}").json()
    assert ragu["steps"][1] == {"section": "Finish", "text": "Toss with pasta."}


def test_uploading_the_same_backup_twice_adds_nothing(client: TestClient):
    upload(client, backup())
    assert upload(client, backup()).json() == summary(imported=0, already_saved=2, photos_added=0)
    assert client.get("/api/v1/recipes").json()["total"] == 2


def test_recipes_whose_link_is_already_saved_are_skipped(client: TestClient):
    saved = {"title": "My ragù", "source_url": "http://example.com/recipes/ragu?utm_source=x"}
    client.post("/api/v1/recipes", json=saved)
    assert upload(client, backup()).json() == summary(imported=1, already_saved=1, photos_added=0)
    titles = [item["title"] for item in client.get("/api/v1/recipes").json()["items"]]
    assert sorted(titles) == ["My ragù", "Toast"]


def test_two_recipes_in_a_backup_may_share_a_link(client: TestClient):
    data = database()
    data["recipes"][1]["org_url"] = data["recipes"][0]["org_url"]
    assert upload(client, backup(data)).json()["imported"] == 2


def test_an_imported_recipe_can_be_edited_and_deleted_and_reimported(client: TestClient):
    upload(client, backup())
    toast = client.get("/api/v1/recipes").json()["items"][0]
    edited = client.put(f"/api/v1/recipes/{toast['id']}", json={"title": "Better toast"})
    assert edited.status_code == 200
    # Editing doesn't make the next import see it as new.
    assert upload(client, backup()).json()["imported"] == 0
    client.delete(f"/api/v1/recipes/{toast['id']}")
    assert upload(client, backup()).json() == summary(imported=1, already_saved=1, photos_added=0)


def test_a_file_that_is_not_a_backup_is_rejected(client: TestClient):
    response = upload(client, io.BytesIO(b"hello"))
    assert response.status_code == 422
    assert response.json()["detail"] == "This file is not a Mealie backup"
    assert client.get("/api/v1/recipes").json()["total"] == 0


def test_upload_needs_a_session(anonymous: TestClient):
    assert upload(anonymous, backup()).status_code == 401


def test_nothing_but_recipes_is_taken_from_the_backup(client: TestClient):
    upload(client, backup())
    assert [user["username"] for user in client.get("/api/v1/users").json()] == ["rosa"]


# Photos

PHOTO = {RAGU_ID: b"ragu-picture"}


def test_photos_in_the_backup_are_offered_with_their_recipe():
    # Photos are read while walking through the backup, not after it has been closed.
    found = [(item.title, item.load_photo()) for item in read_backup(backup(photos=PHOTO))]
    assert found == [("Sunday ragù", b"ragu-picture"), ("Toast", None)]


def test_an_oversized_photo_is_skipped(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("tavola.mealie.MAX_PHOTO_BYTES", 5)
    assert [item.load_photo() for item in read_backup(backup(photos=PHOTO))] == [None, None]


def test_upload_brings_photos_with_the_recipes(client: TestClient):
    upload(client, backup(photos={RAGU_ID: picture("WEBP")}))
    toast, ragu = client.get("/api/v1/recipes").json()["items"]
    assert toast["photo"] is None
    assert client.get(ragu["photo"]["card"]).headers["content-type"] == "image/webp"


def test_a_second_upload_adds_photos_to_recipes_imported_without_them(client: TestClient):
    upload(client, backup())
    assert all(r["photo"] is None for r in client.get("/api/v1/recipes").json()["items"])

    again = upload(client, backup(photos={RAGU_ID: picture("WEBP")}))
    assert again.json() == summary(imported=0, already_saved=2, photos_added=1)
    _, ragu = client.get("/api/v1/recipes").json()["items"]
    first_photo = ragu["photo"]
    assert client.get(first_photo["full"]).status_code == 200

    # A photo already in place is the cook's to keep: a third upload doesn't touch it.
    third = upload(client, backup(photos={RAGU_ID: picture("WEBP", color="blue")}))
    assert third.json()["photos_added"] == 0
    assert client.get("/api/v1/recipes").json()["items"][1]["photo"] == first_photo


def test_a_broken_photo_does_not_stop_the_recipe_importing(client: TestClient):
    response = upload(client, backup(photos={RAGU_ID: b"not a picture"}))
    assert response.json()["imported"] == 2
    assert all(r["photo"] is None for r in client.get("/api/v1/recipes").json()["items"])


# Tags


def test_upload_brings_tags_and_categories_as_tags(client: TestClient):
    upload(client, backup())
    toast, ragu = client.get("/api/v1/recipes").json()["items"]
    assert ragu["tags"] == ["Dinner", "Italian", "Sunday"] and toast["tags"] == []
    assert client.get("/api/v1/recipes", params={"tag": "italian"}).json()["total"] == 1


def test_a_second_upload_adds_tags_to_recipes_imported_without_them(client: TestClient):
    untagged = database()
    untagged["recipes_to_tags"] = untagged["recipes_to_categories"] = []
    upload(client, backup(untagged))
    assert upload(client, backup()).json() == summary(already_saved=2, tags_added=1)
    _, ragu = client.get("/api/v1/recipes").json()["items"]
    assert ragu["tags"] == ["Dinner", "Italian", "Sunday"]
    # The new tags are searchable straight away.
    assert client.get("/api/v1/recipes", params={"q": "sunday italian"}).json()["total"] == 1

    # Tags the cook has since chosen are theirs to keep.
    client.put(f"/api/v1/recipes/{ragu['id']}", json={"title": "Sunday ragù", "tags": ["Mine"]})
    assert upload(client, backup()).json() == summary(already_saved=2)
    assert client.get(f"/api/v1/recipes/{ragu['id']}").json()["tags"] == ["Mine"]
