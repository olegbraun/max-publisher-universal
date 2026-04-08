"""
Добавление читаемой водяной марки на изображения.
"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFile, ImageFont

from .logger import logger

ImageFile.LOAD_TRUNCATED_IMAGES = True


def _load_font(font_size: int):
    """
    Загружает шрифт подходящего размера.
    """
    try:
        font_paths = [
            "arialbd.ttf",
            "arial.ttf",
            "/Library/Fonts/Arial.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
        for font_path in font_paths:
            try:
                return ImageFont.truetype(font_path, font_size)
            except Exception:
                continue
        return ImageFont.load_default()
    except Exception:
        return ImageFont.load_default()


def add_watermark(image_path: str, text: str) -> None:
    """
    Добавляет водяной знак в правый нижний угол изображения.
    """
    try:
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Файл не найден: {image_path}")

        watermark_text = (text or "").replace("https://", "").replace("http://", "").strip()
        if not watermark_text:
            return

        image = Image.open(image_path).convert("RGBA")
        width, height = image.size

        layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        base_size = min(width, height)
        font_size = max(18, int(base_size / 12))
        font = _load_font(font_size)

        max_width = int(width * 0.8)
        while font_size > 12:
            bbox = draw.textbbox((0, 0), watermark_text, font=font, stroke_width=max(2, font_size // 14))
            text_width = bbox[2] - bbox[0]
            if text_width <= max_width:
                break
            font_size -= 1
            font = _load_font(font_size)

        stroke_width = max(2, font_size // 14)
        bbox = draw.textbbox((0, 0), watermark_text, font=font, stroke_width=stroke_width)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]

        margin_right = int(width * 0.06)
        margin_bottom = int(height * 0.06)
        x = width - text_width - margin_right
        y = height - text_height - margin_bottom

        padding = max(6, font_size // 5)
        draw.rounded_rectangle(
            (x - padding, y - padding, x + text_width + padding, y + text_height + padding),
            radius=max(8, font_size // 3),
            fill=(0, 0, 0, 115),
        )

        draw.text(
            (x, y),
            watermark_text,
            font=font,
            fill=(255, 255, 255, 245),
            stroke_width=stroke_width,
            stroke_fill=(0, 0, 0, 230),
        )

        result = Image.alpha_composite(image, layer)
        result.convert("RGB").save(image_path, quality=95)
    except Exception as error:
        logger.error(f"[WATERMARK] Ошибка add_watermark({image_path}): {error}")
        raise
