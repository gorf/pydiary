#coding=utf-8
"""Comment captcha image generator."""
from django.http import HttpResponse
import random
from os import path

try:
    from cStringIO import StringIO
except ImportError:
    try:
        from StringIO import StringIO
    except ImportError:
        from io import BytesIO as StringIO

from PIL import Image, ImageDraw, ImageFont


CHARS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'


def _load_font(size):
    font_file = path.join(path.dirname(__file__), 'actionj.ttf')
    try:
        if path.isfile(font_file):
            return ImageFont.truetype(font_file, size)
    except Exception:
        pass
    try:
        return ImageFont.load_default()
    except Exception:
        return None


def get_validatecode_img(request):
    IMG_W = 100
    IMG_H = 35
    rand_str = ''.join(random.choice(CHARS) for _ in range(4))

    im = Image.new('RGBA', (IMG_W, IMG_H), '#efefef')
    draw = ImageDraw.Draw(im)
    x, y = im.size

    # noise lines
    for _ in range(4):
        draw.line(
            (
                random.randrange(0, x), random.randrange(0, y),
                random.randrange(0, x), random.randrange(0, y),
            ),
            fill=(
                random.randrange(0, 255),
                random.randrange(0, 255),
                random.randrange(0, 255),
            ),
        )

    # draw each character with slight jitter
    for i, ch in enumerate(rand_str):
        font = _load_font(random.randrange(22, 32))
        color = (
            random.randrange(0, 160),
            random.randrange(0, 160),
            random.randrange(0, 160),
        )
        ox = 8 + i * 22 + random.randrange(-2, 3)
        oy = 3 + random.randrange(-2, 4)
        if font is not None:
            draw.text((ox, oy), ch, font=font, fill=color)
        else:
            draw.text((ox, oy), ch, fill=color)

    del draw

    # store lowercase for case-insensitive check
    request.session['vcode'] = rand_str.lower()

    buf = StringIO()
    im.save(buf, 'PNG')
    return HttpResponse(buf.getvalue(), content_type='image/png')
