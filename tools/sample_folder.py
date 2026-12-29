"""Make a small messy folder of generated pictures, for trying Scrapbook safely.

python tools/sample_folder.py "C:\\somewhere\\Scrapbook try"
"""

import os
import shutil
import subprocess
import sys
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont


def picture(path, words, color, taken=None, size=(1200, 800)):
    image = Image.new("RGB", size, color)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, size[1] * 2 // 3, *size), fill=tuple(part // 2 for part in color))
    draw.text((60, 60), words, fill="white", font=ImageFont.load_default(56))
    tags = Image.Exif()
    if taken:
        tags[0x0110] = "ZV-E10"
        tags.get_ifd(0x8769)[0x9003] = f"{taken:%Y:%m:%d %H:%M:%S}"
    image.save(path, exif=tags)


def main(folder):
    pile = os.path.join(folder, "Messy folder")
    if os.path.exists(folder):
        sys.exit(f"{folder} already exists. Choose a new name.")
    for name in ("Camera", "Phone", "From chats", "old stuff"):
        os.makedirs(os.path.join(pile, name))

    def at(*parts):
        return os.path.join(pile, *parts)

    for n in range(1, 13):
        taken = datetime(2025 if n < 5 else 2026, (n * 2 - 1) % 12 + 1, n + 3, 9 + n % 8, 15)
        picture(at("Camera", f"DSC{n:05}.JPG"), f"Camera photo {n}\n{taken:%B %d, %Y}", (40 + n * 14, 120, 200 - n * 12), taken)
    for n, stamp in enumerate(("20260404_093000", "20260404_101500", "20260405_180000", "20251224_200000"), 1):
        picture(at("Phone", f"IMG_{stamp}.jpg"), f"Phone photo {n}\n{stamp}", (190, 90 + n * 20, 70))
    picture(at("Phone", "Screenshot_20260110-120000.png"), "Screenshot", (70, 70, 90), size=(540, 1100))
    picture(at("From chats", "IMG-20260214-WA0003.jpg"), "Sent in a chat", (200, 80, 120))
    picture(at("From chats", "received_123456789.jpeg"), "Sent in a chat\nno date inside", (150, 80, 160))
    shutil.copy2(at("Camera", "DSC00006.JPG"), at("old stuff", "copy of a photo (1).JPG"))  # the same photo twice
    picture(at("old stuff", "DSC00007.JPG"), "Same name as another photo\nbut a different picture", (60, 140, 90), datetime(2026, 2, 10, 8))
    with open(at("Camera", "DSC00008.xmp"), "w") as file:
        file.write("<x:xmpmeta xmlns:x='adobe:ns:meta/'/>")
    with open(at("old stuff", "notes.txt"), "w") as file:
        file.write("This isn't a photo, so Scrapbook leaves it here.\n")
    if ffmpeg := shutil.which("ffmpeg"):
        subprocess.run(
            [ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=2:size=640x360:rate=24",
             "-pix_fmt", "yuv420p", at("Phone", "VID_20260404_110000.mp4")], check=True,
        )  # fmt: skip
    print(f"Made {pile}")


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
