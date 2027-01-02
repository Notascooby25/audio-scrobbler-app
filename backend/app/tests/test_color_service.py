from __future__ import annotations

import io
import socket
import urllib.error
from unittest.mock import MagicMock, patch

from PIL import Image

from backend.app.services.color_service import (
    MAX_IMAGE_BYTES,
    _SafeRedirectHandler,
    extract_dominant_color,
    fetch_and_extract_color,
)

PUBLIC_ADDR_INFO = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]


def _create_test_image(color: tuple[int, int, int], size: tuple[int, int] = (64, 64), format: str = "PNG") -> bytes:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format=format)
    return buf.getvalue()


def test_extract_dominant_color_solid():
    red_bytes = _create_test_image((255, 0, 0))
    green_bytes = _create_test_image((0, 255, 0))
    blue_bytes = _create_test_image((0, 0, 255))

    assert extract_dominant_color(red_bytes) == "#ff0000"
    assert extract_dominant_color(green_bytes) == "#00ff00"
    assert extract_dominant_color(blue_bytes) == "#0000ff"


def test_extract_dominant_color_prefers_vibrant_over_neutral_border():
    # 64x64 image with large white border and vibrant purple center
    img = Image.new("RGB", (64, 64), (255, 255, 255))
    for x in range(16, 48):
        for y in range(16, 48):
            img.putpixel((x, y), (128, 0, 128))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    data = buf.getvalue()

    color = extract_dominant_color(data)
    assert color is not None
    # Saturated color should be picked instead of pure white
    assert color.lower() != "#ffffff"


def test_extract_dominant_color_grayscale():
    gray_bytes = _create_test_image((128, 128, 128))
    color = extract_dominant_color(gray_bytes)
    assert color == "#808080"


def test_extract_dominant_color_invalid_and_empty():
    assert extract_dominant_color(b"") is None
    assert extract_dominant_color(b"corrupted-non-image-data") is None


def test_fetch_and_extract_color_success():
    blue_bytes = _create_test_image((0, 50, 200))
    mock_resp = MagicMock()
    mock_resp.read.return_value = blue_bytes
    mock_resp.__enter__.return_value = mock_resp
    mock_opener = MagicMock()
    mock_opener.open.return_value = mock_resp

    with (
        patch("socket.getaddrinfo", return_value=PUBLIC_ADDR_INFO),
        patch("urllib.request.build_opener", return_value=mock_opener),
    ):
        color = fetch_and_extract_color("https://images.example.com/cover.jpg")
        assert color is not None
        assert color.startswith("#")
        mock_resp.read.assert_called_once_with(MAX_IMAGE_BYTES + 1)


def test_fetch_and_extract_color_handles_network_failure():
    mock_opener = MagicMock()
    mock_opener.open.side_effect = urllib.error.URLError("Connection refused")
    with (
        patch("socket.getaddrinfo", return_value=PUBLIC_ADDR_INFO),
        patch("urllib.request.build_opener", return_value=mock_opener),
    ):
        assert fetch_and_extract_color("https://images.example.com/nonexistent.jpg") is None


def test_fetch_and_extract_color_invalid_url():
    assert fetch_and_extract_color("") is None
    assert fetch_and_extract_color("ftp://invalid.com/file.jpg") is None
    assert fetch_and_extract_color("http://images.example.com/cover.jpg") is None


def test_fetch_and_extract_color_blocks_private_and_loopback_ips():
    with patch("urllib.request.build_opener") as mock_build_opener:
        assert fetch_and_extract_color("https://127.0.0.1/secret") is None
        assert fetch_and_extract_color("https://169.254.169.254/latest/meta-data") is None
        assert fetch_and_extract_color("https://10.0.0.1/internal") is None
        assert fetch_and_extract_color("https://[::1]/secret") is None
        mock_build_opener.assert_not_called()


def test_fetch_and_extract_color_blocks_dns_resolving_to_private_ip():
    private_addr = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("172.17.0.5", 443))]
    with (
        patch("socket.getaddrinfo", return_value=private_addr),
        patch("urllib.request.build_opener") as mock_build_opener,
    ):
        assert fetch_and_extract_color("https://internal.example.com/cover.jpg") is None
        mock_build_opener.assert_not_called()


def test_fetch_and_extract_color_rejects_oversized_payload():
    mock_resp = MagicMock()
    mock_resp.read.return_value = b"x" * (MAX_IMAGE_BYTES + 1)
    mock_resp.__enter__.return_value = mock_resp
    mock_opener = MagicMock()
    mock_opener.open.return_value = mock_resp

    with (
        patch("socket.getaddrinfo", return_value=PUBLIC_ADDR_INFO),
        patch("urllib.request.build_opener", return_value=mock_opener),
        patch("backend.app.services.color_service.extract_dominant_color") as mock_extract,
    ):
        assert fetch_and_extract_color("https://images.example.com/huge.jpg") is None
        mock_extract.assert_not_called()


def test_safe_redirect_handler_blocks_private_redirect():
    handler = _SafeRedirectHandler()
    req = MagicMock()
    try:
        handler.redirect_request(req, None, 302, "Found", {}, "http://127.0.0.1:8001/metrics")
        assert False, "Expected URLError for private redirect"
    except urllib.error.URLError:
        pass
