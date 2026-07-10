"""Génère icon.ico pour le Scanner de mots-clés audio."""
import math
from PIL import Image, ImageDraw

def draw_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size

    # Fond arrondi
    radius = s // 6
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=radius,
                        fill=(30, 30, 46, 255))

    # Barres de la forme d'onde (waveform)
    heights_norm = [0.30, 0.55, 0.80, 0.60, 1.00, 0.75, 0.45, 0.85, 0.55, 0.35]
    n = len(heights_norm)
    bar_w = max(2, int(s * 0.048))
    gap    = max(1, int(s * 0.022))
    total  = n * bar_w + (n - 1) * gap
    x0     = (s - total) // 2
    cy     = int(s * 0.56)
    max_h  = int(s * 0.50)

    # Couleurs dégradées teal→blue→mauve
    palette = [
        (137, 220, 235),  # teal
        (137, 220, 235),
        (137, 180, 250),  # blue
        (137, 180, 250),
        (137, 180, 250),
        (137, 180, 250),
        (203, 166, 247),  # mauve
        (203, 166, 247),
        (203, 166, 247),
        (203, 166, 247),
    ]

    for i, h_norm in enumerate(heights_norm):
        h  = max(bar_w, int(h_norm * max_h))
        x  = x0 + i * (bar_w + gap)
        y1 = cy - h // 2
        y2 = cy + h // 2
        r, g, b = palette[i]
        # Barre principale
        d.rectangle([x, y1, x + bar_w - 1, y2], fill=(r, g, b, 230))
        # Reflet léger sur le dessus
        d.rectangle([x, y1, x + bar_w - 1, y1 + max(1, h // 5)],
                    fill=(255, 255, 255, 60))

    # Loupe (coin haut-droit)
    mg_cx  = int(s * 0.72)
    mg_cy  = int(s * 0.26)
    mg_r   = int(s * 0.13)
    lw     = max(2, int(s * 0.048))
    gc     = (166, 227, 161, 230)   # vert #a6e3a1

    # Cercle de la loupe (fond légèrement teinté)
    d.ellipse([mg_cx - mg_r, mg_cy - mg_r, mg_cx + mg_r, mg_cy + mg_r],
              fill=(166, 227, 161, 35), outline=gc, width=lw)

    # Manche de la loupe
    angle = math.radians(135)
    hx1 = int(mg_cx + mg_r * math.cos(angle))
    hy1 = int(mg_cy + mg_r * math.sin(angle))
    hx2 = int(mg_cx + (mg_r + int(s * 0.14)) * math.cos(angle))
    hy2 = int(mg_cy + (mg_r + int(s * 0.14)) * math.sin(angle))
    d.line([hx1, hy1, hx2, hy2], fill=gc, width=lw)

    return img


def main():
    sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = [draw_icon(sz) for sz in sizes]
    out = "icon.ico"
    frames[0].save(out, format="ICO", sizes=[(sz, sz) for sz in sizes],
                   append_images=frames[1:])
    print(f"icon.ico créé ({len(sizes)} tailles : {sizes})")


if __name__ == "__main__":
    main()
