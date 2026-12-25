"""Draws the app icon (the same shape as web/icon.svg) as .ico: python make_icon.py OUTPUT"""
import sys

from PIL import Image, ImageDraw

image = Image.new("RGBA", (512, 512))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((0, 0, 511, 511), 96, fill="#1f5f5b")
draw.rounded_rectangle((96, 96, 416, 416), 52, outline="white", width=32)
draw.line((184, 262, 236, 314, 332, 202), fill="white", width=36, joint="curve")
for x, y in ((184, 262), (332, 202)):
    draw.ellipse((x - 18, y - 18, x + 18, y + 18), fill="white")
image.save(sys.argv[1], sizes=[(s, s) for s in (16, 32, 48, 64, 128, 256)])
