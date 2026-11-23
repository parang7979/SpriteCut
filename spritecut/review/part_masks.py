"""Render a direction-by-part contact sheet from the exported RGBA layers."""
from PIL import Image, ImageDraw

from .drawing import font


def write_parts_review(bundle, index):
    directions = list(index["views"])
    names = [record["id"] for record in index["parts"]]
    rows = [(None, "Reconstructed"), ("remainder", "Remainder")]
    rows.extend((name, name) for name in names)
    label_width = max(136, max(font(14).getbbox(label)[2] for _, label in rows) + 24)
    width, height = 146, 110
    canvas = Image.new("RGB", (label_width + len(directions)*width, 64 + len(rows)*height), "#1c2933")
    draw = ImageDraw.Draw(canvas)
    draw.text((12, 8), "Directional part layers", font=font(20), fill="white")
    for col, direction in enumerate(directions):
        x = label_width + width*col
        draw.text((x+8, 41), direction, font=font(15), fill="#deebf1")
    for i, (key, label) in enumerate(rows):
        y = 64 + i*height
        draw.text((12, y+height//2-8), label, font=font(14), fill="#d8e6e9")
        for j, direction in enumerate(directions):
            view = index["views"][direction]
            x = label_width + width*j
            draw.rectangle((x+1, y+1, x+width-2, y+height-2), fill="#354853")
            if key is None or key == "remainder":
                record = {"file": view[key or "reconstructed"]}
            else:
                record = view["parts"][key]
            if "file" not in record:
                draw.text((x+12, y+height//2-8), record["visibility"], font=font(14), fill="#bbc9ca")
                continue
            with Image.open(bundle/record["file"]) as layer:
                bounds = layer.getchannel("A").getbbox()
                if not bounds:
                    continue
                tile = layer.crop(bounds)
            # Fit the isolated layer without altering its aspect. The production
            # PNG retains the full registered cell and unchanged joint coordinates.
            scale = min(5, (width-18)/tile.width, (height-22)/tile.height)
            if scale >= 1:
                scale = int(scale)
            tile = tile.resize((max(1, round(tile.width*scale)), max(1, round(tile.height*scale))),
                               Image.Resampling.NEAREST)
            canvas.paste(tile, (x+(width-tile.width)//2, y+5+(height-22-tile.height)//2), tile)
            if record.get("reconstruction") == "inferred":
                draw.text((x+6, y+height-18), "inferred", font=font(12), fill="#ffcf99")
            elif record.get("visibility") == "partial":
                draw.text((x+6, y+height-18), "partial", font=font(12), fill="#ffcf99")
    canvas.save(bundle/"parts-grid.png")
