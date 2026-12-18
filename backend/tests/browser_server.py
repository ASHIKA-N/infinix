"""Disposable browser test backend. Replace only the external SDK client."""

import json
import os
from unittest.mock import MagicMock
from PIL import Image, ImageDraw
import uvicorn
from google import genai

if __name__ == "__main__":
    assert os.environ["DATABASE_URL"].endswith("/check.db")
    image = Image.new("RGB", (600, 240), "white")
    ImageDraw.Draw(image).multiline_text(
        (20, 20),
        "Coffee 22/-\nCampus Toast ?\nSample Plate 45",
        fill="black",
        font_size=32,
    )
    image.save(os.environ["BOARD_FIXTURE"])
    items = [
        dict(
            name=n,
            observed_text=f"{n} {p or '?'}",
            category="Lunch",
            price=p,
            portion=None,
            diet=None,
            category_inferred=False,
            availability="UNSPECIFIED",
            needs_review=p is None,
            review_reason=None,
        )
        for n, p in [("Coffee", "22"), ("Campus Toast", None), ("Sample Plate", "45")]
    ]
    mock = MagicMock()
    mock.return_value.__enter__.return_value.models.generate_content.return_value.text = json.dumps(
        dict(menu_items=items, warnings=[], image_quality="READABLE")
    )
    genai.Client = mock
    uvicorn.run("app.main:app", host="127.0.0.1", port=18117)
