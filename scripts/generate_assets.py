"""Generate crisp PNG and multi-resolution Windows ICO icons for Hailstone.

Draws the minimalist blue ice-crystal emblem (frosted cyan #38BDF8 / #7DD3FC
edges, faceted ice shards, and deep navy #091124 core) using Pillow so no
external SVG rasterizer is required on Windows.
"""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter


def _render_crystal(size: int = 512) -> Image.Image:
    """Render the Hailstone ice-crystal icon at `size`x`size` RGBA."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    cx = cy = size / 2.0
    r_outer = size * 0.43

    def hex_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        rad = math.radians(angle_deg)
        return (cx + radius * math.cos(rad), cy + radius * math.sin(rad))

    outer_pts = [hex_pt(-90 + i * 60, r_outer) for i in range(6)]

    # Soft electric ice-blue outer glow
    glow_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow_layer)
    glow_draw.polygon(outer_pts, outline=(56, 189, 248, 190), width=max(4, size // 28))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(2, size // 26)))
    img = Image.alpha_composite(img, glow_layer)

    draw = ImageDraw.Draw(img, "RGBA")

    # Deep navy core base
    draw.polygon(outer_pts, fill=(9, 17, 36, 250))

    # Faceted ice shading
    facets = [
        ([outer_pts[0], outer_pts[1], (cx, cy)], (125, 211, 252, 110)),
        ([outer_pts[1], outer_pts[2], (cx, cy)], (2, 132, 199, 85)),
        ([outer_pts[2], outer_pts[3], (cx, cy)], (56, 189, 248, 70)),
        ([outer_pts[3], outer_pts[4], (cx, cy)], (12, 74, 110, 140)),
        ([outer_pts[4], outer_pts[5], (cx, cy)], (15, 23, 42, 170)),
        ([outer_pts[5], outer_pts[0], (cx, cy)], (186, 230, 253, 85)),
    ]
    for pts, color in facets:
        draw.polygon(pts, fill=color)

    # Geometric ribs
    rib_w = max(2, size // 64)
    for i in range(3):
        draw.line([outer_pts[i], outer_pts[i + 3]], fill=(125, 211, 252, 210), width=rib_w)

    # Frosted cyan outer border
    border_w = max(3, size // 32)
    draw.polygon(outer_pts, outline=(125, 211, 252, 255), width=border_w)
    # Crisp inner highlight rim
    inner_rim = [hex_pt(-90 + i * 60, r_outer * 0.94) for i in range(6)]
    draw.polygon(inner_rim, outline=(224, 242, 254, 180), width=max(1, size // 128))

    # Central deep-navy diamond + glowing cyan core
    r_diamond_v = size * 0.21
    r_diamond_h = size * 0.16
    diamond = [
        (cx, cy - r_diamond_v),
        (cx + r_diamond_h, cy),
        (cx, cy + r_diamond_v),
        (cx - r_diamond_h, cy),
    ]
    draw.polygon(diamond, fill=(9, 17, 36, 255), outline=(224, 242, 254, 240), width=max(2, size // 64))

    r_core_v = size * 0.12
    r_core_h = size * 0.09
    core = [
        (cx, cy - r_core_v),
        (cx + r_core_h, cy),
        (cx, cy + r_core_v),
        (cx - r_core_h, cy),
    ]
    draw.polygon(core, fill=(56, 189, 248, 235))
    return img


def generate_all(assets_dir: Path | None = None) -> tuple[Path, Path]:
    """Generate `hailstone.png` and `hailstone.ico` in `assets/`."""
    root = Path(__file__).resolve().parent.parent
    target = assets_dir or (root / "assets")
    target.mkdir(parents=True, exist_ok=True)

    hi_res = _render_crystal(512)
    png_path = target / "hailstone.png"
    hi_res.resize((256, 256), Image.Resampling.LANCZOS).save(png_path, format="PNG")

    ico_path = target / "hailstone.ico"
    ico_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    hi_res.save(ico_path, format="ICO", sizes=ico_sizes)
    return png_path, ico_path


if __name__ == "__main__":
    png, ico = generate_all()
    print(f"Generated {png} and {ico}")
