"""Safe handling of uploaded images and PDFs.

* File types are detected from magic bytes, never from file name or client MIME type.
* Images are decoded with a pixel limit (decompression bomb protection), auto-rotated,
  downscaled and re-encoded as JPEG, which strips all metadata (EXIF/GPS).
"""

import io
from dataclasses import dataclass

import filetype
import pillow_heif
import pypdfium2 as pdfium
from PIL import Image, ImageOps

pillow_heif.register_heif_opener()

# Hard upper bound for decoded image size (about 80 megapixels).
Image.MAX_IMAGE_PIXELS = 80_000_000

IMAGE_KINDS = {"jpeg", "png", "webp", "heic", "heif"}


class UnsupportedFile(ValueError):
    pass


def detect_kind(data: bytes) -> str:
    if data[:5] == b"%PDF-":
        return "pdf"
    kind = filetype.guess(data[:8192])
    if kind is None:
        raise UnsupportedFile("unsupported_file_type")
    ext = kind.extension
    if ext == "jpg":
        ext = "jpeg"
    if ext not in IMAGE_KINDS:
        raise UnsupportedFile("unsupported_file_type")
    return ext


def load_image(data: bytes, max_edge: int) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data)) as img:
            img = ImageOps.exif_transpose(img)
            img = img.convert("RGB")
            img.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
            return img.copy()
    except Image.DecompressionBombError as e:
        raise UnsupportedFile("image_too_large") from e
    except UnsupportedFile:
        raise
    except Exception as e:  # corrupt or malicious file
        raise UnsupportedFile("invalid_image") from e


def encode_jpeg(img: Image.Image, quality: int = 85) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)  # no exif passed -> metadata stripped
    return buf.getvalue()


@dataclass
class RenderedPage:
    image: Image.Image
    text: str


def render_pdf(data: bytes, max_edge: int, max_pages: int) -> list[RenderedPage]:
    try:
        pdf = pdfium.PdfDocument(data)
    except Exception as e:
        raise UnsupportedFile("invalid_pdf") from e
    try:
        if len(pdf) > max_pages:
            raise UnsupportedFile("too_many_pages")
        pages: list[RenderedPage] = []
        for i in range(len(pdf)):
            page = pdf[i]
            try:
                width, height = page.get_size()
                longest = max(width, height) or 1
                scale = min(max_edge / longest, 4.0)
                bitmap = page.render(scale=scale)
                img = bitmap.to_pil().convert("RGB")
                try:
                    textpage = page.get_textpage()
                    text = textpage.get_text_range()[:20_000]
                    textpage.close()
                except Exception:
                    text = ""
                pages.append(RenderedPage(image=img, text=text.strip()))
            finally:
                page.close()
        return pages
    finally:
        pdf.close()
