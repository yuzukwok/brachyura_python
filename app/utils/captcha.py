"""Slider captcha solver — ported and extended from MediaCrawler tools/slider_util.py.

Provides:
- _get_track_simple / _get_track  : generate human-like mouse movement tracks
- find_slider_offset               : OpenCV template matching to locate the gap
- solve_slider                     : high-level Playwright helper

Optional deps (not in base requirements):
    pip install Pillow opencv-python
"""
from __future__ import annotations

import asyncio
import random
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.async_api import Page


def _get_track_simple(distance: int) -> list[int]:
    """Generate a mouse-drag track for *distance* pixels.

    Accelerates for the first 2/3 of the distance then decelerates,
    mimicking a real human drag motion.
    """
    track: list[int] = []
    current = 0.0
    mid = distance * 2 / 3
    t = 0.2
    v = 0.0
    while current < distance:
        a = 4.0 if current < mid else -3.0
        v0 = v
        v = v0 + a * t
        move = v0 * t + 0.5 * a * t * t
        current += move
        track.append(round(move))
    return track


def _get_track(distance: int) -> list[int]:
    """Like _get_track_simple but with subtle random jitter to appear more human."""
    track = _get_track_simple(distance)
    return [max(1, step + random.randint(-1, 1)) for step in track]


def find_slider_offset(bg_path: str, slider_path: str) -> int:
    """Use OpenCV template matching to find the X offset of the slider gap.

    Args:
        bg_path:     File path to the background image (contains the gap).
        slider_path: File path to the slider piece image.

    Returns:
        X pixel offset where the slider piece fits into the gap.

    Raises:
        ImportError: If ``opencv-python`` or ``Pillow`` is not installed.
    """
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise ImportError(
            "opencv-python is required for slider captcha solving. "
            "Install with: pip install opencv-python"
        ) from exc

    from PIL import Image  # Pillow

    bg_img = np.array(Image.open(bg_path).convert("RGB"))
    slider_img = np.array(Image.open(slider_path).convert("RGB"))

    bg_gray = cv2.cvtColor(bg_img, cv2.COLOR_RGB2GRAY)
    slider_gray = cv2.cvtColor(slider_img, cv2.COLOR_RGB2GRAY)

    result = cv2.matchTemplate(bg_gray, slider_gray, cv2.TM_CCOEFF_NORMED)
    _, _, _, max_loc = cv2.minMaxLoc(result)
    return int(max_loc[0])


async def solve_slider(
    page: "Page",
    bg_selector: str,
    slider_handle_selector: str,
    *,
    bg_screenshot_path: str = "/tmp/captcha_bg.png",
    slider_screenshot_path: str = "/tmp/captcha_slider.png",
) -> bool:
    """Playwright helper: screenshot captcha elements, compute offset, drag slider.

    Args:
        page:                    Playwright ``Page`` instance.
        bg_selector:             CSS selector for the background (gap) element.
        slider_handle_selector:  CSS selector for the draggable slider handle.
        bg_screenshot_path:      Temp path used to save the background screenshot.
        slider_screenshot_path:  Temp path used to save the slider piece screenshot.

    Returns:
        ``True`` if the drag completed without raising an exception.
    """
    await page.locator(bg_selector).screenshot(path=bg_screenshot_path)
    await page.locator(slider_handle_selector).screenshot(path=slider_screenshot_path)

    offset = find_slider_offset(bg_screenshot_path, slider_screenshot_path)
    track = _get_track(offset)

    handle_box = await page.locator(slider_handle_selector).bounding_box()
    if not handle_box:
        return False

    start_x = handle_box["x"] + handle_box["width"] / 2
    start_y = handle_box["y"] + handle_box["height"] / 2

    await page.mouse.move(start_x, start_y)
    await page.mouse.down()
    await asyncio.sleep(0.3 + random.uniform(0, 0.2))

    current_x = start_x
    for step in track:
        current_x += step
        await page.mouse.move(
            current_x,
            start_y + random.uniform(-2, 2),
            steps=1,
        )
        await asyncio.sleep(random.uniform(0.01, 0.03))

    await asyncio.sleep(0.2 + random.uniform(0, 0.1))
    await page.mouse.up()
    return True
