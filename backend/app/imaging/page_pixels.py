"""Page images as pixel arrays, and which pixels hold ink.

A page image is a grayscale PNG (see page preparation). Image analysis works on a boolean ink
mask: `True` where the pen wrote, `False` on paper.
"""

import io

import numpy as np
from numpy.typing import NDArray
from PIL import Image, UnidentifiedImageError

type GrayPixels = NDArray[np.uint8]
"""A grayscale image, rows first: 0 is black, 255 is white."""

type InkMask = NDArray[np.bool_]
"""Ink pixels of an image, rows first."""

GRAY_LEVEL_COUNT = 256


class UnreadablePageImageError(ValueError):
    """The stored page image is not a PNG that can be decoded."""


def gray_pixels_from_png(png_bytes: bytes) -> GrayPixels:
    """Decode a PNG page image into grayscale pixels.

    Args:
        png_bytes: The PNG file, as stored for a page.

    Returns:
        The pixels, rows first.

    Raises:
        UnreadablePageImageError: If the bytes are not an image Pillow can decode.
    """
    try:
        with Image.open(io.BytesIO(png_bytes)) as image:
            grayscale_image = image.convert("L")
            return np.asarray(grayscale_image, dtype=np.uint8)
    except (UnidentifiedImageError, OSError) as error:
        message = f"the page image cannot be decoded ({type(error).__name__})"
        raise UnreadablePageImageError(message) from error


def ink_mask_from_gray_pixels(pixels: GrayPixels) -> InkMask:
    """Separate ink from paper with Otsu's threshold, which adapts to faint or dark scans.

    Args:
        pixels: A grayscale page image.

    Returns:
        `True` for every pixel darker than the threshold.
    """
    threshold = otsu_threshold(pixels)
    return pixels < threshold


def otsu_threshold(pixels: GrayPixels) -> int:
    """Find the gray level that best splits the pixels into a dark and a light group.

    Args:
        pixels: A grayscale image.

    Returns:
        The threshold: levels below it count as dark.
    """
    histogram = np.bincount(pixels.ravel(), minlength=GRAY_LEVEL_COUNT).astype(np.float64)
    levels = np.arange(GRAY_LEVEL_COUNT, dtype=np.float64)
    dark_counts = np.cumsum(histogram)
    dark_sums = np.cumsum(histogram * levels)
    total_count = dark_counts[-1]
    total_sum = dark_sums[-1]
    light_counts = total_count - dark_counts
    with np.errstate(divide="ignore", invalid="ignore"):
        dark_means = dark_sums / dark_counts
        light_means = (total_sum - dark_sums) / light_counts
        between_class_variance = dark_counts * light_counts * (dark_means - light_means) ** 2
    between_class_variance = np.nan_to_num(between_class_variance, nan=0.0)
    best_last_dark_level = int(np.argmax(between_class_variance))
    return best_last_dark_level + 1
