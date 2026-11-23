"""Compare observed, newly painted and completed parts in registered coordinates."""
import numpy as np
from PIL import Image, ImageDraw

from .drawing import font


def review_triplet(source_root, original, output_root, completed, size):
    def read(root, record, observed=False):
        if "file" not in record:
            return Image.new("RGBA", size)
        path = record.get("observed_file", record["file"]) if observed else record["file"]
        with Image.open(root / path) as im:
            return im.convert("RGBA")

    before = read(source_root, original, observed=True)
    after = read(output_root, completed)
    missing = np.asarray(before.getchannel("A")) == 0
    rgba = np.asarray(after)
    paint = Image.fromarray(np.where(missing[:, :, None], rgba, 0))
    return before, paint, after


def write_repair_comparison(source_root, source_index, output_root, output_index):
    directions = list(output_index["views"])
    names = [p["id"] for p in output_index["parts"]]
    size = tuple(output_index["cell"])
    field, row_height, header = 84, 99, 95
    label_width = max(138, max(font(15).getbbox(n)[2] for n in names) + 24)
    width = label_width + field * 3 * len(directions)
    sheet = Image.new("RGB", (width, header + row_height * len(names)), "#172731")
    draw = ImageDraw.Draw(sheet)
    draw.text((15, 8), "Directional parts / occlusion repairs", font=font(23), fill="#f2f6f5")
    for j, direction in enumerate(directions):
        x = label_width + 3 * field * j
        draw.text((x + 1.5 * field, 45), direction, anchor="mt", font=font(17), fill="#f2f6f5")
        for i, name in enumerate(("Observed", "Paint", "Complete")):
            color = "#efc889" if i == 1 else "#bdcdd4"
            draw.text((x + (i + .5) * field, 70), name, anchor="mt", font=font(13), fill=color)
    for row, name in enumerate(names):
        y = header + row_height * row
        draw.text((12, y + row_height//2), name, anchor="lm", font=font(15), fill="#e0e8e9")
        for col, direction in enumerate(directions):
            src = source_index["views"][direction]["parts"][name]
            dst = output_index["views"][direction]["parts"][name]
            triplet = review_triplet(source_root, src, output_root, dst, size)
            bounds = triplet[-1].getchannel("A").getbbox()
            x = label_width + 3 * field * col
            draw.rectangle((x+1, y+1, x+3*field-3, y+row_height-3), fill="#344854")
            if bounds:
                bw, bh = bounds[2]-bounds[0], bounds[3]-bounds[1]
                zoom = min(6, (field-10)/bw, (row_height-29)/bh)
                if zoom >= 1:
                    zoom = int(zoom)
                scaled = max(1, int(bw*zoom)), max(1, int(bh*zoom))
                for i, layer in enumerate(triplet):
                    tile = layer.crop(bounds).resize(scaled, Image.Resampling.NEAREST)
                    sheet.paste(tile, (x+i*field+(field-scaled[0])//2, y+(row_height-18-scaled[1])//2), tile)
            count = int(np.count_nonzero(triplet[1].getchannel("A")))
            if src["visibility"] == "hidden" and count:
                caption = f"Inferred  +{count} px"
            elif count:
                caption = f"+{count} px"
            elif not bounds:
                caption = src["visibility"]
            else:
                caption = ""
            if caption:
                draw.text((x+1.5*field, y+row_height-19), caption, anchor="mt",
                          font=font(12), fill="#f4d59c")
    sheet.save(output_root / "parts-before-after.png")
