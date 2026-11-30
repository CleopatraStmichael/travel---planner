"""
Builds the Plannd'It itinerary PDF: navy, gold and white, easy to read and exciting to open.
"""

import os
from datetime import date
from io import BytesIO

import requests
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether,
                                PageBreak, Image, CondPageBreak)

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.fonts import addMapping

# ---------- fonts: Cardo (elegant headings) + Montserrat (clean, easy-to-read text) ----------
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
FONT_FILES = {
    "Heading": "Cardo-Bold.ttf", "HeadingItalic": "Cardo-Italic.ttf",
    "Body": "Montserrat-Regular.ttf", "BodyMedium": "Montserrat-Medium.ttf",
    "BodyBold": "Montserrat-SemiBold.ttf", "BodyItalic": "Montserrat-Italic.ttf",
}
try:
    for name, file in FONT_FILES.items():
        pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, file)))
    # so <b> and <i> inside text use the right Montserrat files
    addMapping("Body", 0, 0, "Body"); addMapping("Body", 1, 0, "BodyBold")
    addMapping("Body", 0, 1, "BodyItalic"); addMapping("Body", 1, 1, "BodyBold")
    HEAD, HEAD_ITALIC, BODY, BODY_MEDIUM, BODY_BOLD = "Heading", "HeadingItalic", "Body", "BodyMedium", "BodyBold"
    GLYPHS = set(pdfmetrics.getFont("Body").face.charToGlyph)     # characters Montserrat can draw
except Exception as e:                       # fonts folder missing? fall back to the built-in fonts
    print("PDF font error:", e)
    HEAD, HEAD_ITALIC, BODY, BODY_MEDIUM, BODY_BOLD = "Times-Bold", "Times-Italic", "Helvetica", "Helvetica", "Helvetica-Bold"
    GLYPHS = None

NAVY = colors.HexColor("#0B1F3A")
NAVY_SOFT = colors.HexColor("#1D3557")
GOLD = colors.HexColor("#C9A54C")
GOLD_DARK = colors.HexColor("#A8862F")
GOLD_LIGHT = colors.HexColor("#E8D9AE")
IVORY = colors.HexColor("#FAF7F0")
CREAM = colors.HexColor("#FBF6E9")
LINE = colors.HexColor("#E7E1D2")
GREY = colors.HexColor("#5B6472")
GREEN = colors.HexColor("#1E5E3A")
RED = colors.HexColor("#8A2A1B")

PAGE_W, PAGE_H = A4
MARGIN = 18 * mm
WIDTH = PAGE_W - 2 * MARGIN

# ---------- text styles ----------
S = {
    "cover_brand": ParagraphStyle("cb", fontName=HEAD, fontSize=15, leading=18, textColor=GOLD, alignment=TA_CENTER),
    "cover_kicker": ParagraphStyle("ck", fontName=BODY_BOLD, fontSize=9, leading=12, textColor=GOLD_DARK,
                                   alignment=TA_CENTER, spaceBefore=16),
    "cover_title": ParagraphStyle("ct", fontName=HEAD, fontSize=40, leading=46, textColor=NAVY, alignment=TA_CENTER),
    "cover_sub": ParagraphStyle("cs", fontName=BODY, fontSize=11, leading=15, textColor=GREY, alignment=TA_CENTER),
    "summary": ParagraphStyle("su", fontName=HEAD_ITALIC, fontSize=15, leading=22, textColor=NAVY, alignment=TA_CENTER),
    "h1": ParagraphStyle("h1", fontName=HEAD, fontSize=24, leading=29, textColor=NAVY, spaceBefore=4, spaceAfter=2),
    "h2": ParagraphStyle("h2", fontName=HEAD, fontSize=15, leading=19, textColor=NAVY, spaceBefore=14, spaceAfter=6),
    "intro": ParagraphStyle("in", fontName=BODY, fontSize=9.5, leading=14, textColor=GREY, spaceAfter=10),
    "body": ParagraphStyle("bo", fontName=BODY, fontSize=9.5, leading=15.5, textColor=colors.HexColor("#1C2430")),
    "label": ParagraphStyle("la", fontName=BODY_BOLD, fontSize=8, leading=11, textColor=GOLD_DARK),
    "small": ParagraphStyle("sm", fontName=BODY, fontSize=8.5, leading=12, textColor=GREY),
    "white": ParagraphStyle("wh", fontName=BODY_BOLD, fontSize=11, leading=14, textColor=colors.white),
    "day_title": ParagraphStyle("dt", fontName=HEAD, fontSize=14, leading=18, textColor=colors.white),
    "white_small": ParagraphStyle("ws", fontName=BODY, fontSize=9, leading=12, textColor=GOLD_LIGHT),
    "fact_label": ParagraphStyle("fl", fontName=BODY_BOLD, fontSize=7.5, leading=10, textColor=GOLD_DARK),
    "fact_value": ParagraphStyle("fv", fontName=BODY_BOLD, fontSize=10.5, leading=14, textColor=NAVY),
    "big_number": ParagraphStyle("bn", fontName=HEAD, fontSize=34, leading=38, textColor=GOLD, alignment=TA_CENTER),
    "big_label": ParagraphStyle("bl", fontName=BODY_BOLD, fontSize=9, leading=12, textColor=GOLD_LIGHT, alignment=TA_CENTER),
}


def safe(text):
    """Escapes text for the PDF and removes characters the font can't draw (like emoji)."""
    text = str(text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    if GLYPHS is None:                   # built-in fonts: only basic characters
        text = text.replace("₦", "NGN ")
        for a, b in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'), ("–", "-"), ("—", "-"), ("…", "..."), ("≈", "~")):
            text = text.replace(a, b)
        return text.encode("latin-1", "ignore").decode("latin-1").strip()
    return "".join(ch for ch in text if ord(ch) in GLYPHS or ch in "\n").strip()


def naira(amount):
    return f"₦{round(amount):,}" if GLYPHS else f"NGN {round(amount):,}"


def heading(title, intro=None):
    """A section heading with a short gold line under it."""
    parts = [CondPageBreak(60 * mm), Paragraph(safe(title), S["h1"])]
    line = Table([[""]], colWidths=[18 * mm], rowHeights=[2])
    line.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), GOLD)]))
    line.hAlign = "LEFT"
    parts += [line, Spacer(1, 6)]
    if intro:
        parts.append(Paragraph(safe(intro), S["intro"]))
    return parts


def card(rows, col_widths, header=False, zebra=True):
    """A tidy table with soft lines, used all over the PDF."""
    table = Table(rows, colWidths=col_widths)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINE),
        ("BOX", (0, 0), (-1, -1), 0.6, LINE),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY)]
    if zebra:
        for r in range(1 if header else 0, len(rows)):
            if r % 2 == 0:
                style.append(("BACKGROUND", (0, r), (-1, r), IVORY))
    table.setStyle(TableStyle(style))
    return table


def checkbox_list(items, columns=1):
    """Items with an empty square to tick by hand."""
    box = Table([[""]], colWidths=[3.6 * mm], rowHeights=[3.6 * mm])
    box.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.9, GOLD_DARK)]))
    rows = [[box, Paragraph(safe(item), S["body"])] for item in items]
    table = Table(rows, colWidths=[8 * mm, WIDTH / columns - 8 * mm])
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
    ]))
    return table


def fetch_cover_photo(photos, width, height):
    """Downloads the trip's hero photo and crops it to fit the cover. Returns None if it can't."""
    hero = (photos or {}).get("hero")
    if not hero:
        return None
    try:
        data = requests.get(hero.get("thumb") or hero["url"], timeout=10,
                            headers={"User-Agent": "PlanndIt/1.0"}).content
        picture = PILImage.open(BytesIO(data)).convert("RGB")
        want = width / height
        w, h = picture.size
        if w / h > want:                       # too wide: trim the sides
            new_w = int(h * want)
            picture = picture.crop(((w - new_w) // 2, 0, (w - new_w) // 2 + new_w, h))
        else:                                  # too tall: trim top and bottom
            new_h = int(w / want)
            picture = picture.crop((0, (h - new_h) // 2, w, (h - new_h) // 2 + new_h))
        output = BytesIO()
        picture.save(output, "JPEG", quality=85)
        output.seek(0)
        return Image(output, width=width, height=height), hero
    except Exception as e:
        print("PDF photo error:", e)
        return None


def make_pdf(saved, app_name):
    trip, plan = saved["trip"], saved["plan"]
    budget, links = saved.get("budget") or {}, saved.get("links") or {}
    weather, visa = saved.get("weather"), plan.get("visa") or {}
    start = date.fromisoformat(trip["start"])
    days_to_go = (start - date.today()).days

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=16 * mm, bottomMargin=18 * mm,
                            title=f"{app_name} - Your trip to {trip['destination']}", author=app_name)
    story = []

    # ===================== COVER =====================
    story.append(Paragraph(safe(app_name).upper(), S["cover_brand"]))
    story.append(Spacer(1, 8))
    photo = fetch_cover_photo(saved.get("photos"), WIDTH, 95 * mm)
    if photo:
        story.append(photo[0])
        story.append(Paragraph(f"Photo: {safe(photo[1].get('credit'))} / {safe(photo[1].get('source'))}", S["small"]))
    story.append(Paragraph("YOUR JOURNEY TO", S["cover_kicker"]))
    story.append(Paragraph(safe(trip["destination"]), S["cover_title"]))
    story.append(Paragraph(f"{safe(trip['start_pretty'])}  -  {safe(trip['end_pretty'])}", S["cover_sub"]))
    story.append(Spacer(1, 12))

    facts = [
        ("TRIP", trip.get("trip_type_name", "")), ("DAYS", trip["days"]),
        ("TRAVELLERS", trip["travellers"]), ("STYLE", trip["style"]), ("BUDGET", naira(trip["budget"])),
    ]
    fact_row = [[Paragraph(label, S["fact_label"]), Paragraph(safe(value), S["fact_value"])] for label, value in facts]
    fact_table = Table([[Table([[a], [b]], colWidths=[WIDTH / 5 - 6]) for a, b in fact_row]], colWidths=[WIDTH / 5] * 5)
    fact_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.8, GOLD_LIGHT), ("INNERGRID", (0, 0), (-1, -1), 0.5, GOLD_LIGHT),
        ("BACKGROUND", (0, 0), (-1, -1), CREAM), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(fact_table)
    story.append(Spacer(1, 14))

    if days_to_go > 0:
        countdown = Table([[Paragraph(str(days_to_go), S["big_number"])],
                           [Paragraph(f"DAY{'S' if days_to_go != 1 else ''} TO GO UNTIL YOUR ADVENTURE BEGINS", S["big_label"])]],
                          colWidths=[WIDTH])
        countdown.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY),
                                       ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
        story.append(countdown)
        story.append(Spacer(1, 14))
    if plan.get("summary"):
        story.append(Paragraph(safe(plan["summary"]), S["summary"]))
    story.append(PageBreak())

    # ===================== AT A GLANCE =====================
    story += heading("Your trip at a glance", "Everything important, on one page.")
    airports_out = ", ".join(f"{a['name']} ({a['code']})" for a in links.get("origin_airports", [])) or trip["origin"]
    airports_in = ", ".join(f"{a['name']} ({a['code']})" for a in links.get("destination_airports", [])) or trip["destination"]
    glance = [
        ("Travelling from", trip["origin"]), ("Destination", trip["destination"]),
        ("Dates", f"{trip['start_pretty']} - {trip['end_pretty']} ({trip['days']} days)"),
        ("Who's going", f"{trip.get('trip_type_name', '')}, {trip['travellers']} traveller{'s' if trip['travellers'] > 1 else ''}"),
        ("Departure airport", airports_out), ("Arrival airport", airports_in),
        ("Visa", visa.get("requirement", "Check before you travel")),
        ("Your budget", naira(trip["budget"])),
    ]
    if budget.get("has_rates"):
        glance.append(("This plan costs about", naira(budget["estimate"])))
        glance.append(("Recommended budget", naira(budget["recommended"])))
    if budget.get("local"):
        glance.append(("Local currency", f"{budget['local']['code']} - {naira(1000)} is about {budget['local']['code']} "
                                          f"{budget['local']['thousand_naira']:,.2f}"))
    story.append(card([[Paragraph(f"<b>{safe(a)}</b>", S["body"]), Paragraph(safe(b), S["body"])] for a, b in glance],
                      [55 * mm, WIDTH - 55 * mm]))

    # Airport reminder
    story.append(Spacer(1, 14))
    reminder = Table([[Paragraph("DON'T MISS YOUR FLIGHT", S["label"])],
                      [Paragraph("Be at the airport <b>at least 3 hours before</b> an international flight "
                                 "(2 hours for a local flight). Check in online 24 hours before, and keep your "
                                 "passport, visa and tickets in your hand luggage.", S["body"])]],
                     colWidths=[WIDTH])
    reminder.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CREAM), ("LINEBEFORE", (0, 0), (0, -1), 3, GOLD),
                                  ("LEFTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (-1, -1), 6),
                                  ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story.append(reminder)

    # Weather
    if weather and weather.get("days"):
        story += [Spacer(1, 8)] + heading("Weather", "Live forecast." if weather["mode"] == "forecast"
                                          else "What the weather was like on these dates last year, as a guide.")
        rows = [[Paragraph(f"<b>{h}</b>", S["white"]) for h in ("Day", "Sky", "High / Low", "Rain")]]
        for d in weather["days"]:
            rows.append([Paragraph(safe(d["date"]), S["body"]), Paragraph(safe(d["description"]), S["body"]),
                         Paragraph(f"{d['high']} / {d['low']} C", S["body"]), Paragraph(safe(d["rain"]), S["body"])])
        story.append(card(rows, [35 * mm, 50 * mm, 35 * mm, WIDTH - 120 * mm], header=True))

    # ===================== DAY BY DAY =====================
    story.append(PageBreak())
    story += heading("Your day-by-day plan", f"Planned around your budget of {naira(trip['budget'])}.")
    for day in plan["days"]:
        top = Table([[Paragraph(f"{safe(day['label']).upper()}  |  {safe(day['date'])}", S["white_small"])],
                     [Paragraph(safe(day.get("title")), S["day_title"])]], colWidths=[WIDTH])
        top.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 12),
                                 ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                                 ("LINEBELOW", (0, -1), (-1, -1), 2, GOLD)]))
        parts = [[Paragraph(label.upper(), S["label"]), Paragraph(safe(day.get(key)), S["body"])]
                 for label, key in (("Morning", "morning"), ("Afternoon", "afternoon"), ("Evening", "evening"), ("Food", "food"))
                 if day.get(key)]
        if day.get("tip"):
            parts.append([Paragraph("LOCAL TIP", S["label"]), Paragraph(f"<i>{safe(day['tip'])}</i>", S["body"])])
        body = Table(parts, colWidths=[28 * mm, WIDTH - 28 * mm])
        body.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LINEBELOW", (0, 0), (-1, -2), 0.4, LINE), ("BOX", (0, 0), (-1, -1), 0.6, LINE),
            ("BACKGROUND", (0, len(parts) - 1), (-1, len(parts) - 1), CREAM if day.get("tip") else colors.white),
        ]))
        story.append(KeepTogether([top, body, Spacer(1, 14)]))

    # ===================== BUDGET =====================
    story.append(PageBreak())
    story += heading("Your budget", "This plan is built around your budget. Figures are estimates; check live prices before you book.")
    rows = [[Paragraph("<b>Item</b>", S["white"]), Paragraph("<b>Estimate</b>", S["white"])]]
    if budget.get("has_rates"):
        for item in budget["items"]:
            rows.append([Paragraph(safe(item["name"]), S["body"]), Paragraph(naira(item["amount"]), S["body"])])
        rows.append([Paragraph("<b>This plan costs about</b>", S["body"]), Paragraph(f"<b>{naira(budget['estimate'])}</b>", S["body"])])
    rows.append([Paragraph("<b>Your budget</b>", S["body"]), Paragraph(f"<b>{naira(trip['budget'])}</b>", S["body"])])
    if budget.get("has_rates"):
        rows.append([Paragraph("Recommended budget", S["body"]), Paragraph(naira(budget["recommended"]), S["body"])])
    if budget.get("local"):
        rows.append([Paragraph(f"Your budget in {budget['local']['code']}", S["body"]),
                     Paragraph(f"{budget['local']['code']} {round(budget['local']['budget']):,}", S["body"])])
    story.append(card(rows, [WIDTH - 60 * mm, 60 * mm], header=True))
    if budget.get("message"):
        colour = RED if budget.get("status") == "low" else GREEN
        story.append(Spacer(1, 8))
        story.append(Paragraph(f'<font color="{colour.hexval()}"><b>{safe(budget["message"])}</b></font>', S["body"]))
        story.append(Paragraph(safe(budget.get("advice")), S["small"]))
    for title, key in (("How this plan saves you money", "money_saving_tips"), ("What a bigger budget adds", "with_more_money")):
        if plan.get(key):
            story.append(Paragraph(title, S["h2"]))
            for item in plan[key]:
                story.append(Paragraph(f'<font color="{GOLD_DARK.hexval()}">&#8226;</font>&nbsp;&nbsp;{safe(item)}', S["body"]))

    # ===================== VISA =====================
    if visa:
        story += [CondPageBreak(120 * mm)] + heading("Visa & entry", f"For travellers with a {trip.get('passport', '')} passport.")
        badge = Table([[Paragraph(f"<b>{safe(visa.get('requirement'))}</b>", S["white"])]])
        badge.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 12),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 12)]))
        badge.hAlign = "LEFT"
        story += [badge, Spacer(1, 6)]
        if visa.get("summary"):
            story.append(Paragraph(safe(visa["summary"]), S["body"]))
            story.append(Spacer(1, 8))
        facts = [(label, visa.get(key)) for label, key in (("Processing time", "processing_time"), ("Typical fee", "fee"),
                                                            ("Stay allowed", "stay_allowed"), ("Where to apply", "where_to_apply"))
                 if visa.get(key)]
        if facts:
            story.append(card([[Paragraph(f"<b>{a}</b>", S["body"]), Paragraph(safe(b), S["body"])] for a, b in facts],
                              [45 * mm, WIDTH - 45 * mm]))
        if visa.get("how_to_apply"):
            story.append(Paragraph("How to apply", S["h2"]))
            for number, step in enumerate(visa["how_to_apply"], start=1):
                story.append(Paragraph(f'<font color="{GOLD_DARK.hexval()}"><b>{number}.</b></font>&nbsp;&nbsp;{safe(step)}', S["body"]))
        if visa.get("documents"):
            story.append(Paragraph("Documents you'll usually need", S["h2"]))
            story.append(checkbox_list(visa["documents"]))
        story.append(Spacer(1, 6))
        story.append(Paragraph("Entry rules can change at short notice. Confirm the latest requirements before you book, "
                               "for example at iatatravelcentre.com or the official embassy website.", S["small"]))

    # ===================== CHECKLISTS =====================
    story.append(PageBreak())
    story += heading("Your travel checklist", "Tick each item off as you go.")
    story.append(Paragraph("Before you go", S["h2"]))
    story.append(checkbox_list(plan.get("before_you_go") or []))
    if plan.get("packing"):
        story.append(Paragraph("Pack these", S["h2"]))
        story.append(checkbox_list(plan["packing"]))
    story.append(Paragraph("After you return", S["h2"]))
    story.append(checkbox_list(plan.get("after_you_return") or []))

    # ===================== GOOD TO KNOW & FLIGHTS =====================
    if plan.get("good_to_know"):
        story += [Spacer(1, 10)] + heading("Good to know")
        for item in plan["good_to_know"]:
            story.append(Paragraph(f'<font color="{GOLD_DARK.hexval()}">&#8226;</font>&nbsp;&nbsp;{safe(item)}', S["body"]))
            story.append(Spacer(1, 3))

    if links.get("flights"):
        story += [Spacer(1, 10)] + heading("Compare flight prices", "Tap a link to see live prices for your dates.")
        for link in links["flights"]:
            story.append(Paragraph(f'<link href="{link["url"].replace("&", "&amp;")}"><font color="{GOLD_DARK.hexval()}">'
                                   f'<u>{safe(link["name"])}</u></font></link>', S["body"]))
            story.append(Spacer(1, 3))

    story.append(Spacer(1, 22))
    story.append(Paragraph("Bon voyage! Enjoy every moment.", S["summary"]))

    # ---------- page decoration ----------
    def cover_page(canvas, document):
        canvas.saveState()
        canvas.setFillColor(GOLD)
        canvas.rect(0, PAGE_H - 7, PAGE_W, 7, stroke=0, fill=1)
        canvas.rect(0, 0, PAGE_W, 7, stroke=0, fill=1)
        canvas.restoreState()

    def other_pages(canvas, document):
        canvas.saveState()
        canvas.setFillColor(NAVY)
        canvas.rect(0, PAGE_H - 12 * mm, PAGE_W, 12 * mm, stroke=0, fill=1)
        canvas.setFillColor(GOLD)
        canvas.rect(0, PAGE_H - 12 * mm - 2, PAGE_W, 2, stroke=0, fill=1)
        canvas.setFont(HEAD, 13)
        canvas.drawString(MARGIN, PAGE_H - 8 * mm, safe(app_name))
        canvas.setFont(BODY, 8)
        canvas.setFillColor(GOLD_LIGHT)
        canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - 8 * mm, f"{safe(trip['destination'])}  |  {safe(trip['start_pretty'])}")
        canvas.setFillColor(GREY)
        canvas.drawCentredString(PAGE_W / 2, 9 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.topMargin = 20 * mm
    doc.build(story, onFirstPage=cover_page, onLaterPages=other_pages)
    return buffer.getvalue()
