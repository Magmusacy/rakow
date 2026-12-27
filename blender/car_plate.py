# makes blender/car_plate.png (fictional Polish plate). run: .venv/bin/python blender/car_plate.py
from PIL import Image, ImageDraw, ImageFont
W, H = 1040, 228
im = Image.new("RGB", (W, H), (232, 232, 228))
d = ImageDraw.Draw(im)
d.rounded_rectangle([3, 3, W - 4, H - 4], 20, outline=(20, 20, 20), width=8)
d.rectangle([11, 11, 92, H - 12], fill=(20, 60, 160))
F = lambda s: ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf", s)
d.text((51, 180), "PL", font=F(52), fill=(245, 245, 245), anchor="mm")
import math
for k in range(12):
    a = k * math.pi / 6
    d.ellipse([51 + 26 * math.cos(a) - 3, 75 + 26 * math.sin(a) - 3, 51 + 26 * math.cos(a) + 3, 75 + 26 * math.sin(a) + 3], fill=(245, 205, 20))
t = "TKI RAK1"
size = 200
while d.textlength(t, font=F(size)) > W - 150:
    size -= 2
d.text(((W + 92) / 2, H / 2 + 4), t, font=F(size), fill=(14, 14, 16), anchor="mm")
im.save(__file__.replace("car_plate.py", "car_plate.png"))
