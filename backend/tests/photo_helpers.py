import io

from PIL import Image


def picture(
    image_format: str = "JPEG",
    size: tuple[int, int] = (1200, 400),
    color: str = "red",
    orientation: int | None = None,
) -> bytes:
    """A real image file of one flat color, optionally tagged with an EXIF orientation."""
    image = Image.new("RGB", size, color)
    buffer = io.BytesIO()
    exif = Image.Exif()
    if orientation:
        exif[0x0112] = orientation
    image.save(buffer, image_format, exif=exif)
    return buffer.getvalue()
