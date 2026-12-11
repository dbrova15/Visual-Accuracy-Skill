"""Build small original labeled-by-ID diagnostic raster fixtures."""

from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
INK = "#182B43"
PAPER = "#F0ECE5"
TEAL = "#167C82"
SKIN = "#BF805E"
CLAY = "#A45C43"
AMBER = "#EEAF4A"


def canvas():
    image = Image.new("RGB", (320, 240), PAPER)
    return image, ImageDraw.Draw(image)


def limb(draw, points, color, width=19):
    draw.line(points, fill=color, width=width, joint="curve")
    radius = width // 2
    for x, y in points:
        draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color)


def hand():
    image, draw = canvas()
    draw.rounded_rectangle((144, 170, 190, 229), radius=10, fill=SKIN)
    draw.rounded_rectangle((102, 106, 221, 191), radius=23, fill=SKIN)
    for index, tip in enumerate((66, 53, 49, 61, 79)):
        x = 105 + 25 * index
        limb(draw, [(x, 129), (x, tip)], SKIN, 15)
    limb(draw, [(112, 164), (76, 134), (65, 109)], SKIN, 18)
    return image


def person(variant):
    image, draw = canvas()
    draw.line((34, 213, 292, 213), fill=TEAL, width=3)
    y = -23 if variant == "floating" else 0
    head = (119, 18, 198, 99) if variant == "stylized" else (136, 29, 179, 73)
    draw.ellipse(tuple(value + y if index % 2 else value for index, value in enumerate(head)), fill=SKIN)
    draw.rounded_rectangle((128, 73+y, 184, 144+y), radius=16, fill=TEAL)
    limb(draw, [(145, 140+y), (134, 172+y), (130, 201+y)], INK)
    limb(draw, [(170, 140+y), (183, 172+y), (191, 201+y)], INK)
    limb(draw, [(129, 91+y), (103, 113+y), (98, 142+y)], SKIN, 13)
    if variant == "joint":
        limb(draw, [(184, 92), (211, 115)], SKIN, 13)
        limb(draw, [(230, 129), (251, 158)], SKIN, 13)
    else:
        limb(draw, [(184, 92+y), (209, 116+y), (213, 138+y)], SKIN, 13)
    if variant == "occluded":
        draw.rounded_rectangle((50, 89, 126, 211), radius=3, fill=CLAY)
        draw.line((58, 94, 117, 94), fill=AMBER, width=4)
    return image


def horse():
    image, draw = canvas()
    for points in [
        [(104, 134), (120, 166), (109, 205)],
        [(138, 133), (144, 170), (150, 205)],
        [(220, 132), (213, 162), (224, 205)],
        [(247, 133), (256, 166), (250, 205)],
    ]:
        limb(draw, points, CLAY, 12)
        x, y = points[-1]
        draw.polygon([(x-6, y-3), (x+6, y-3), (x+16, y+2), (x+15, y+9), (x+3, y+7),
                      (x-1, y+12), (x-6, y+11), (x-7, y+6), (x-15, y+8), (x-16, y+2)],
                     fill=INK)
    draw.ellipse((82, 94, 264, 149), fill=CLAY)
    draw.polygon([(103, 128), (86, 80), (62, 70), (39, 94), (57, 108), (81, 103), (95, 140)], fill=CLAY)
    draw.polygon([(72, 77), (66, 52), (86, 72), (96, 54), (93, 89)], fill=CLAY)
    draw.ellipse((63, 80, 68, 85), fill=INK)
    limb(draw, [(251, 108), (279, 121), (292, 169)], INK, 9)
    return image


def vehicle():
    image, draw = canvas()
    draw.polygon([(42, 120), (86, 109), (117, 71), (202, 71), (240, 110), (283, 122),
                  (287, 163), (38, 163)], fill=TEAL)
    draw.polygon([(105, 108), (124, 80), (200, 80), (224, 107)], fill=PAPER)
    draw.ellipse((72, 137, 124, 195), fill=INK)
    draw.ellipse((84, 151, 112, 182), fill=AMBER)
    draw.polygon([(215, 139), (264, 137), (272, 168), (252, 168), (266, 190), (228, 194),
                  (216, 172), (235, 158)], fill=INK)
    draw.rectangle((237, 158, 252, 177), fill=AMBER)
    return image


def building():
    image, draw = canvas()
    draw.polygon([(58, 90), (178, 57), (267, 99), (267, 181), (178, 198), (58, 169)], fill=CLAY)
    draw.line([(178, 57), (178, 198)], fill=INK, width=4)
    for left, join, right in [(104, 90, 110), (117, 121, 128), (153, 153, 143), (160, 186, 171)]:
        draw.line([(58, left), (178, join), (267, right)], fill=PAPER, width=4)
    draw.rectangle((119, 120, 151, 174), fill=INK)
    return image


def creature():
    image, draw = canvas()
    draw.line((27, 197, 296, 197), fill=TEAL, width=3)
    for x in (98, 156, 214):
        limb(draw, [(x, 115), (x-28, 147), (x-23, 191)], INK, 9)
        limb(draw, [(x+17, 124), (x+28, 153), (x+43, 192)], TEAL, 12)
    draw.ellipse((73, 86, 234, 136), fill=TEAL)
    draw.ellipse((39, 71, 105, 118), fill=TEAL)
    draw.ellipse((51, 83, 61, 93), fill=AMBER)
    return image


def sprite_sheet():
    image = Image.new("RGBA", (144, 48))
    draw = ImageDraw.Draw(image)
    for x, width, height in [(12, 24, 29), (54, 36, 41), (108, 24, 29)]:
        bottom = 44
        draw.rounded_rectangle((x, bottom-height, x+width-1, bottom), radius=5, fill=TEAL)
        draw.rectangle((x+6, bottom-height+6, x+13, bottom-height+12), fill=AMBER)
    return image


def main():
    images = {
        "a1": hand(), "a2": person("joint"), "a3": horse(), "a4": vehicle(),
        "a5": building(), "a6": person("floating"), "a7": sprite_sheet(),
        "a8": person("stylized"), "a9": creature(), "a10": person("normal"),
        "a14": person("occluded"),
    }
    for name, image in images.items():
        image.save(HERE / f"{name}.png", optimize=True)


if __name__ == "__main__":
    main()
