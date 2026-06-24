"""
Generates a breakdown PNG image for each Splitwise expense.
"""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


_FONT_SIZE_TITLE = 22
_FONT_SIZE_HEADER = 17
_FONT_SIZE_BODY = 15
_PADDING = 30
_LINE_H = 26
_WIDTH = 520
_BG = (255, 255, 255)
_TITLE_COLOR = (30, 30, 30)
_HEADER_COLOR = (60, 100, 180)
_BODY_COLOR = (60, 60, 60)
_TOTAL_COLOR = (20, 20, 20)
_DIVIDER_COLOR = (200, 200, 200)
_SUBTOTAL_BG = (245, 247, 252)


def _try_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNSText.ttf",
        "/Library/Fonts/Arial.ttf",
    ]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _draw_row(draw: ImageDraw.ImageDraw, y: int, label: str, amount: float | None,
              font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
              color: tuple, indent: int = 0) -> int:
    x = _PADDING + indent
    draw.text((x, y), label, font=font, fill=color)
    if amount is not None:
        amt_str = f"${amount:.2f}"
        draw.text((_WIDTH - _PADDING, y), amt_str, font=font, fill=color, anchor="ra")
    return y + _LINE_H


def _category_label(cat: str) -> str:
    return {"plan": "Plan (equal share)", "equipment": "Equipment",
            "services": "Services", "one_time": "One-time charges"}.get(cat, cat)


def generate_receipt(
    expense_name: str,
    month_label: str,
    lines: list[dict],
    charges_by_phone: dict[str, dict[str, float]],
    out_path: str | Path,
) -> Path:
    """
    lines: list of {"number": "...", "label": "..."}
    charges_by_phone: { phone_number_digits: { plan, equipment, services, one_time } }
    """
    out_path = Path(out_path)

    # Pre-calculate height
    row_count = 2  # title + month
    for line in lines:
        row_count += 2  # line header + blank
        charges = charges_by_phone.get(line["number"], {})
        row_count += sum(1 for v in charges.values() if v > 0)
        row_count += 2  # subtotal + spacer
    row_count += 3  # divider + grand total + padding

    height = _PADDING * 2 + row_count * _LINE_H + 20
    img = Image.new("RGB", (_WIDTH, height), _BG)
    draw = ImageDraw.Draw(img)

    font_title = _try_font(_FONT_SIZE_TITLE)
    font_header = _try_font(_FONT_SIZE_HEADER)
    font_body = _try_font(_FONT_SIZE_BODY)

    y = _PADDING

    # Title
    draw.text((_WIDTH // 2, y), f"{expense_name}", font=font_title,
              fill=_TITLE_COLOR, anchor="ma")
    y += _LINE_H + 4
    draw.text((_WIDTH // 2, y), f"T-Mobile Bill — {month_label}", font=font_body,
              fill=(120, 120, 120), anchor="ma")
    y += _LINE_H + 10

    # Divider
    draw.line((_PADDING, y, _WIDTH - _PADDING, y), fill=_DIVIDER_COLOR, width=1)
    y += 12

    grand_total = 0.0

    for line in lines:
        phone = line["number"]
        label = line["label"]
        charges = charges_by_phone.get(phone, {
            "plan": 0.0, "equipment": 0.0, "services": 0.0, "one_time": 0.0
        })
        subtotal = sum(charges.values())
        grand_total += subtotal

        # Line person header
        y = _draw_row(draw, y, label, None, font_header, _HEADER_COLOR)

        for cat in ["plan", "equipment", "services", "one_time"]:
            amt = charges.get(cat, 0.0)
            if amt > 0:
                y = _draw_row(draw, y, _category_label(cat), amt, font_body, _BODY_COLOR, indent=20)

        if len(lines) > 1:
            # Subtotal row with background
            sub_y = y
            draw.rectangle([_PADDING, sub_y, _WIDTH - _PADDING, sub_y + _LINE_H], fill=_SUBTOTAL_BG)
            y = _draw_row(draw, sub_y, "  Subtotal", subtotal, font_body, _TOTAL_COLOR, indent=20)

        y += 6

    # Grand total
    draw.line((_PADDING, y, _WIDTH - _PADDING, y), fill=(180, 180, 180), width=1)
    y += 10
    total_font = _try_font(_FONT_SIZE_HEADER)
    y = _draw_row(draw, y, "Total", grand_total, total_font, _TOTAL_COLOR)

    # Crop to actual content
    img = img.crop((0, 0, _WIDTH, y + _PADDING))
    img.save(out_path, "PNG")
    return out_path


if __name__ == "__main__":
    # Quick visual test
    test_charges = {
        "2125550100": {"plan": 45.00, "equipment": 20.00, "services": 5.00, "one_time": 0.0},
        "2125550101": {"plan": 45.00, "equipment": 0.0, "services": 5.00, "one_time": 10.00},
    }
    out = generate_receipt(
        expense_name="Usman Family",
        month_label="June 2026",
        lines=[
            {"number": "2125550100", "label": "Usman"},
            {"number": "2125550101", "label": "Usman Wife"},
        ],
        charges_by_phone=test_charges,
        out_path="/tmp/test_receipt.png",
    )
    print(f"Generated: {out}")
