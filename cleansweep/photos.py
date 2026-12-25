"""Previews and similar photo matching. Only reads image files."""
import io
import os
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageOps

from .scanner import Cancelled

READABLE = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
DECODERS = ("JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF")
SIZES = {"small": 160, "large": 1200}
BITS = 128
MAX_DIFFERENCE = 10
Image.MAX_IMAGE_PIXELS = 200_000_000
_slots = threading.Semaphore(4)


def can_read(item):
    return item.kind == "file" and item.ext in READABLE and not item.online_only


def _open(path, size):
    image = Image.open(path, formats=DECODERS)
    image.draft("RGB", (size, size))
    return image


def preview(path, size):
    side = SIZES.get(size, SIZES["small"])
    with _slots, _open(path, side) as source:
        image = ImageOps.exif_transpose(source)
        image.thumbnail((side, side))
        image = image.convert("RGBA")
        flat = Image.new("RGB", image.size, "white")
        flat.paste(image, mask=image.getchannel("A"))
        result = io.BytesIO()
        flat.save(result, "JPEG", quality=82)
        return result.getvalue()


def signature(path):
    """Return a 128-bit description of how the picture looks, and its width and height.

    The description is None for nearly blank pictures, which would all look alike.
    """
    with _open(path, 128) as source:
        width, height = Image.open(path, formats=DECODERS).size
        image = ImageOps.exif_transpose(source)
        if (image.width > image.height) != (width > height):
            width, height = height, width
        grey = image.convert("L").resize((9, 9), Image.Resampling.BOX)
    pixels = list(grey.tobytes())
    if max(pixels) - min(pixels) < 16:
        return None, width, height
    bits = 0
    for y in range(8):
        for x in range(8):
            here = pixels[y * 9 + x]
            bits = bits << 2 | (here < pixels[y * 9 + x + 1]) << 1 | (here < pixels[(y + 1) * 9 + x])
    return f"{bits:032x}", width, height


def _bands(bits):
    # With more bands than allowed differences, similar pictures always share at least one band.
    count = MAX_DIFFERENCE + 1
    for band in range(count):
        low, high = band * BITS // count, (band + 1) * BITS // count
        yield band, bits >> low & ((1 << high - low) - 1)


def find_similar(items, fingerprints, cache, progress, cancelled):
    """Return groups of photos that look alike, highest resolution first, and all picture sizes."""
    photos, seen = [], set()
    for item in items.values():
        if can_read(item) and item.size and not item.needed:
            # Exact copies belong in the duplicate list, so only one of them takes part here.
            content = (item.size, fingerprints.get(item.id, item.id))
            if content not in seen:
                seen.add(content)
                photos.append(item)
    progress["checked"], progress["to_check"] = 0, len(photos)

    def read(item):
        if cancelled():
            raise Cancelled
        found = cache.get_look(item)
        if not found:
            try:
                found = signature(item.path)
                cache.put_look(item, *found)
            except Exception:
                # Damaged pictures fail in many different ways. None of them matter here.
                found = None
        progress["checked"] += 1
        return item, found

    try:
        with ThreadPoolExecutor(min(8, os.cpu_count() or 4)) as pool:
            looks = [(item, *found) for item, found in pool.map(read, photos) if found]
    finally:
        cache.save()

    pixels = {item.id: (width, height) for item, _, width, height in looks}
    looks = [(item, int(bits, 16), width, height) for item, bits, width, height in looks if bits]
    looks.sort(key=lambda look: (-look[2] * look[3], -look[0].size, look[0].path))
    groups, index = [], defaultdict(list)
    for item, bits, width, height in looks:
        if cancelled():
            raise Cancelled
        candidates = {number for key in _bands(bits) for number in index.get(key, ())}
        best = None
        for number in candidates:
            other = groups[number]
            difference = (bits ^ other["bits"]).bit_count()
            shape = width / height / other["shape"]
            if difference <= MAX_DIFFERENCE and 0.97 < shape < 1.03 and (best is None or difference < best[0]):
                best = difference, number
        if best:
            groups[best[1]]["items"].append(item.id)
        else:
            for key in _bands(bits):
                index[key].append(len(groups))
            groups.append({"bits": bits, "shape": width / height, "items": [item.id]})
    found = [{"items": group["items"]} for group in groups if len(group["items"]) > 1]
    found.sort(key=lambda g: -sum(items[i].size for i in g["items"][1:]))
    return found, pixels
