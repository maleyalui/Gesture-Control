"""WAvy icon: solid red rounded square with a big white W"""

from PIL import Image, ImageDraw

RED = (220, 38, 38, 255)

def orb_icon(size=64, camera_on=False):
    ss = 4
    n = size * ss
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, n - 1, n - 1], radius=int(n * 0.22), fill=RED)

    # big w
    l, r = n * 0.14, n * 0.86
    top, bot = n * 0.24, n * 0.76
    q = (r - l) / 4
    pts = [(l, top), (l + q, bot), (l + 2 * q, top + (bot - top) * 0.28),
           (l + 3 * q, bot), (r, top)]
    w = int(n * 0.115)

    d.line(pts, fill=(255, 255, 255, 255), width=w, joint="curve")

    for x,y in (pts[0], pts[-1]):
        d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=(255, 255, 255, 255))

    if camera_on:
        pr = n * 0.16
        px, py = n * 0.80, n * 0.80
        d.ellipse([px - pr * 1.3, py - pr * 1.3, px + pr * 1.3, py + pr * 1.3], fill=(255, 255, 255, 255))
        d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(34, 197, 94, 255))
    return img.resize((size, size), Image.LANCZOS)