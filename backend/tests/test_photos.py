import io
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient
from photo_helpers import picture
from PIL import Image

from tavola import fetching, photos
from tavola.config import Settings
from tavola.fetching import FetchError, fetch_image


def new_recipe(client: TestClient, **fields) -> dict:
    response = client.post("/api/v1/recipes", json={"title": "Ragù", **fields})
    assert response.status_code == 201, response.text
    return response.json()


def put_photo(client: TestClient, recipe_id: str, data: bytes, name: str = "photo.jpg"):
    return client.put(f"/api/v1/recipes/{recipe_id}/photo", files={"file": (name, data)})


def opened(response) -> Image.Image:
    assert response.status_code == 200, response.text
    return Image.open(io.BytesIO(response.content))


# Uploading


def test_a_recipe_starts_without_a_photo(client: TestClient):
    recipe = new_recipe(client)
    assert recipe["photo"] is None
    assert client.get(f"/api/v1/recipes/{recipe['id']}/photo/card").status_code == 404


def test_upload_makes_a_card_crop_and_a_full_picture(client: TestClient):
    recipe = new_recipe(client)
    updated = put_photo(client, recipe["id"], picture(size=(3000, 1000))).json()
    assert updated["updated_at"] > recipe["updated_at"]

    card = opened(client.get(updated["photo"]["card"]))
    assert card.format == "WEBP" and card.size == (800, 600)
    # The full picture keeps its shape, scaled down to a sensible size for screens.
    full = opened(client.get(updated["photo"]["full"]))
    assert full.format == "WEBP" and full.size == (1600, 533)
    # The list of recipes carries the photo too.
    assert client.get("/api/v1/recipes").json()["items"][0]["photo"] == updated["photo"]


def test_the_original_file_is_kept_exactly(client: TestClient):
    recipe = new_recipe(client)
    data = picture("PNG", size=(40, 30))
    put_photo(client, recipe["id"], data, "photo.png")
    response = client.get(f"/api/v1/recipes/{recipe['id']}/photo/original")
    assert response.content == data
    assert response.headers["content-type"] == "image/png"


def test_small_pictures_are_not_enlarged_in_the_full_version(client: TestClient):
    recipe = new_recipe(client)
    updated = put_photo(client, recipe["id"], picture(size=(400, 300))).json()
    assert opened(client.get(updated["photo"]["full"])).size == (400, 300)


def test_sideways_phone_photos_are_turned_upright(client: TestClient):
    recipe = new_recipe(client)
    # Stored 400 wide by 200 tall, with a note saying the camera was rotated a quarter turn.
    updated = put_photo(client, recipe["id"], picture(size=(400, 200), orientation=6)).json()
    assert opened(client.get(updated["photo"]["full"])).size == (200, 400)


@pytest.mark.parametrize("image_format", ["JPEG", "PNG", "WEBP", "GIF"])
def test_common_picture_formats_are_accepted(client: TestClient, image_format: str):
    recipe = new_recipe(client)
    assert put_photo(client, recipe["id"], picture(image_format)).status_code == 200


def test_transparent_pictures_keep_their_transparency(client: TestClient):
    recipe = new_recipe(client)
    buffer = io.BytesIO()
    Image.new("RGBA", (100, 100), (255, 0, 0, 0)).save(buffer, "PNG")
    updated = put_photo(client, recipe["id"], buffer.getvalue()).json()
    assert opened(client.get(updated["photo"]["full"])).mode == "RGBA"


@pytest.mark.parametrize(
    "data",
    [b"", b"just some text", b"<svg xmlns='http://www.w3.org/2000/svg'/>", picture("BMP")],
)
def test_files_that_are_not_usable_pictures_are_rejected(client: TestClient, data: bytes):
    recipe = new_recipe(client)
    assert put_photo(client, recipe["id"], data).status_code == 422
    assert client.get(f"/api/v1/recipes/{recipe['id']}").json()["photo"] is None


def test_oversized_uploads_are_rejected(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    recipe = new_recipe(client)
    monkeypatch.setattr(photos, "MAX_BYTES", 100)
    assert put_photo(client, recipe["id"], picture()).status_code == 413


def test_pictures_with_too_many_pixels_are_rejected(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    recipe = new_recipe(client)
    monkeypatch.setattr(photos, "MAX_PIXELS", 1000)
    assert put_photo(client, recipe["id"], picture(size=(100, 100))).status_code == 422


def test_a_rejected_upload_leaves_the_existing_photo_alone(client: TestClient):
    recipe = new_recipe(client)
    before = put_photo(client, recipe["id"], picture()).json()["photo"]
    assert put_photo(client, recipe["id"], b"not a picture").status_code == 422
    assert client.get(f"/api/v1/recipes/{recipe['id']}").json()["photo"] == before
    assert client.get(before["card"]).status_code == 200


# Replacing and removing


def test_replacing_a_photo_changes_its_address(client: TestClient):
    recipe = new_recipe(client)
    first = put_photo(client, recipe["id"], picture(color="red")).json()["photo"]
    second = put_photo(client, recipe["id"], picture("PNG", color="blue")).json()["photo"]
    # A new address, so no device keeps showing the old picture from its cache.
    assert first["card"] != second["card"]
    red, green, blue = opened(client.get(second["card"])).convert("RGB").getpixel((10, 10))
    assert blue > 200 and red < 50
    # Only one original is kept, even though the file type changed.
    original = client.get(f"/api/v1/recipes/{recipe['id']}/photo/original")
    assert original.headers["content-type"] == "image/png"


def test_photos_may_be_cached_for_good_but_only_privately(client: TestClient):
    recipe = new_recipe(client)
    photo = put_photo(client, recipe["id"], picture()).json()["photo"]
    cache = client.get(photo["card"]).headers["cache-control"]
    assert "private" in cache and "immutable" in cache


def test_removing_a_photo(client: TestClient, settings: Settings):
    recipe = new_recipe(client)
    photo = put_photo(client, recipe["id"], picture()).json()["photo"]
    response = client.delete(f"/api/v1/recipes/{recipe['id']}/photo")
    assert response.status_code == 200 and response.json()["photo"] is None
    assert client.get(photo["card"]).status_code == 404
    assert not (settings.data_dir / "photos" / recipe["id"]).exists()
    # Removing a photo that isn't there is not an error.
    assert client.delete(f"/api/v1/recipes/{recipe['id']}/photo").status_code == 200


def test_editing_a_recipe_keeps_its_photo(client: TestClient):
    recipe = new_recipe(client)
    photo = put_photo(client, recipe["id"], picture()).json()["photo"]
    edited = client.put(f"/api/v1/recipes/{recipe['id']}", json={"title": "Better ragù"}).json()
    assert edited["photo"] == photo


def test_deleting_a_recipe_deletes_its_photo_files(client: TestClient, settings: Settings):
    recipe = new_recipe(client)
    put_photo(client, recipe["id"], picture())
    folder = settings.data_dir / "photos" / recipe["id"]
    assert sorted(path.name for path in folder.iterdir()) == [
        "card.webp",
        "full.webp",
        "original.jpg",
    ]
    client.delete(f"/api/v1/recipes/{recipe['id']}")
    assert not folder.exists()


def test_photos_need_a_session_and_a_real_recipe(client: TestClient):
    recipe = new_recipe(client)
    photo = put_photo(client, recipe["id"], picture()).json()["photo"]
    stranger = TestClient(client.app)
    assert stranger.get(photo["card"]).status_code == 401
    assert put_photo(stranger, recipe["id"], picture()).status_code == 401
    missing = "00000000-0000-4000-8000-000000000000"
    assert put_photo(client, missing, picture()).status_code == 404
    assert client.get(f"/api/v1/recipes/{missing}/photo/card").status_code == 404
    assert client.get(f"/api/v1/recipes/{recipe['id']}/photo/huge").status_code == 422


# Photos from the web


@pytest.fixture
def web_photos(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    """A pretend internet of pictures."""
    pictures = {"https://example.com/ragu.jpg": picture(color="green")}

    def fake_fetch(url: str) -> bytes:
        if url not in pictures:
            raise FetchError("not found")
        return pictures[url]

    monkeypatch.setattr(fetching, "fetch_image", fake_fetch)
    return pictures


def test_saving_a_recipe_with_a_photo_link_keeps_a_local_copy(client: TestClient, web_photos):
    recipe = new_recipe(client, photo_url="https://example.com/ragu.jpg")
    red, green, blue = opened(client.get(recipe["photo"]["card"])).convert("RGB").getpixel((5, 5))
    assert green > 100 and red < 50
    # The link itself isn't kept: the recipe no longer depends on the other site.
    assert "photo_url" not in recipe


@pytest.mark.parametrize("url", ["https://example.com/gone.jpg", "https://example.com/page"])
def test_a_photo_that_cannot_be_fetched_does_not_stop_the_save(
    client: TestClient, web_photos, url: str
):
    web_photos["https://example.com/page"] = b"<html>not a picture</html>"
    recipe = new_recipe(client, photo_url=url)
    assert recipe["photo"] is None and recipe["title"] == "Ragù"


def test_editing_with_a_photo_link_replaces_the_photo(client: TestClient, web_photos):
    recipe = new_recipe(client)
    first = put_photo(client, recipe["id"], picture()).json()["photo"]
    body = {"title": "Ragù", "photo_url": "https://example.com/ragu.jpg"}
    edited = client.put(f"/api/v1/recipes/{recipe['id']}", json=body).json()
    assert edited["photo"] != first


def test_photo_links_to_private_addresses_are_not_fetched(client: TestClient):
    recipe = new_recipe(client, photo_url="http://127.0.0.1:8080/api/v1/users")
    assert recipe["photo"] is None


def test_fetch_image_downloads_pictures_and_refuses_pages(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(fetching, "check_public", lambda url: None)
    data = picture()

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/photo.jpg":
            assert request.headers["accept"] == "image/*"
            return httpx2.Response(200, headers={"content-type": "image/jpeg"}, content=data)
        return httpx2.Response(200, headers={"content-type": "text/html"}, text="<html>")

    transport = httpx2.MockTransport(handler)
    assert fetch_image("https://example.com/photo.jpg", transport=transport) == data
    with pytest.raises(FetchError):
        fetch_image("https://example.com/page", transport=transport)


def test_fetch_image_stops_at_the_size_limit(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(fetching, "check_public", lambda url: None)
    monkeypatch.setattr(fetching, "MAX_IMAGE_BYTES", 100)
    transport = httpx2.MockTransport(lambda request: httpx2.Response(200, content=b"x" * 500))
    with pytest.raises(FetchError, match="too large"):
        fetch_image("https://example.com/huge.jpg", transport=transport)


def test_photo_storage_survives_a_leftover_from_an_interrupted_save(tmp_path: Path):
    (tmp_path / "photos" / "abc.incoming").mkdir(parents=True)
    (tmp_path / "photos" / "abc.incoming" / "junk").write_text("half-written")
    photos.save_photo(tmp_path, "abc", picture())
    assert sorted(p.name for p in (tmp_path / "photos").iterdir()) == ["abc"]
    assert photos.photo_file(tmp_path, "abc", "card").is_file()
