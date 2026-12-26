from __future__ import annotations

import io
import ipaddress
import logging
import socket
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image

logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB cap to prevent OOM DoS


def _is_public_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return (
        ip.is_global
        and not ip.is_private
        and not ip.is_loopback
        and not ip.is_link_local
        and not ip.is_reserved
        and not ip.is_multicast
        and not ip.is_unspecified
    )


def _validate_public_https_url(image_url: str) -> bool:
    if not image_url:
        return False
    parsed = urllib.parse.urlparse(image_url)
    if parsed.scheme.lower() != "https":
        return False
    hostname = parsed.hostname
    if not hostname:
        return False
    port = parsed.port or 443

    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        return _is_public_ip(hostname)

    try:
        addr_infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except OSError:
        return False
    if not addr_infos:
        return False

    for info in addr_infos:
        sockaddr = info[4]
        if not sockaddr or not _is_public_ip(sockaddr[0]):
            return False
    return True


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _validate_public_https_url(newurl):
            raise urllib.error.URLError("Blocked redirect to disallowed target")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def extract_dominant_color(image_bytes: bytes) -> str | None:
    """Extract a representative dominant hex color (#rrggbb) from image bytes.

    Uses adaptive quantization on a resized thumbnail. If vibrant/saturated colors
    exist in the top palette, selects the most prominent one; otherwise falls back
    to the most frequent color. Returns None if decoding fails.
    """
    if not image_bytes:
        return None

    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            # Convert to RGB mode (handles RGBA, Palette, Grayscale)
            rgb_img = img.convert("RGB")
            # Downscale to 64x64 for fast analysis
            small_img = rgb_img.resize((64, 64), Image.Resampling.BILINEAR)

            # Quantize down to 8 dominant adaptive palette colors
            quantized = small_img.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
            palette = quantized.getpalette()
            if not palette:
                return None

            raw_counts = quantized.getcolors()
            if not raw_counts:
                return None

            # Sort by frequency descending: list of (count, palette_index)
            sorted_counts = sorted(raw_counts, key=lambda item: item[0], reverse=True)

            candidates: list[tuple[int, int, int, int]] = []
            for count, idx in sorted_counts:
                r = palette[idx * 3]
                g = palette[idx * 3 + 1]
                b = palette[idx * 3 + 2]
                candidates.append((count, r, g, b))

            if not candidates:
                return None

            # Check if there is a vibrant/saturated color among the top candidates
            # Saturated: difference between max and min channel >= 36, and not near-black/near-white
            vibrant_candidate = None
            for count, r, g, b in candidates:
                saturation = max(r, g, b) - min(r, g, b)
                brightness = (r + g + b) / 3
                if saturation >= 36 and 20 <= brightness <= 235:
                    vibrant_candidate = (r, g, b)
                    break

            if vibrant_candidate:
                r, g, b = vibrant_candidate
            else:
                # Fall back to the most frequent color
                _, r, g, b = candidates[0]

            return f"#{r:02x}{g:02x}{b:02x}"
    except Exception as exc:
        logger.debug("Failed to extract dominant colour from image bytes: %s", exc)
        return None


def fetch_and_extract_color(image_url: str, timeout: float = 2.5) -> str | None:
    """Fetch image bytes from a public HTTPS URL and extract dominant hex color.

    Safely returns None on disallowed URLs, oversized payloads, network errors, or timeouts.
    """
    if not _validate_public_https_url(image_url):
        return None

    try:
        req = urllib.request.Request(image_url, headers={"User-Agent": "AudioScrobbler/1.0"})
        opener = urllib.request.build_opener(_SafeRedirectHandler)
        with opener.open(req, timeout=timeout) as response:
            data = response.read(MAX_IMAGE_BYTES + 1)
            if len(data) > MAX_IMAGE_BYTES:
                logger.warning("Artwork payload exceeded %d bytes for %s", MAX_IMAGE_BYTES, image_url)
                return None
            return extract_dominant_color(data)
    except Exception as exc:
        logger.debug("Failed to fetch or extract colour for %s: %s", image_url, exc)
        return None
