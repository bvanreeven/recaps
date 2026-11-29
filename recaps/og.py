from __future__ import annotations

from pathlib import Path

from .common import DATA_DIR, SITE_SRC
from .logos import team_file, team_large_file

OG_DIR = DATA_DIR / "og"
DESIGN_DIR = SITE_SRC / "og"
WIDTH, HEIGHT = 1200, 630
PANEL_X, PANEL_Y, PANEL_SIZE = 90, 158, 314
EMBLEM_SIZE = 220
TEXT_X = 472
TEXT_WIDTH = WIDTH - 90 - TEXT_X
TITLE_SIZES = (88, 80, 72, 64, 56, 48)
MARK_GAP, TITLE_GAP, SUBTITLE_GAP = 16, 26, 20
SUBTITLE = "Samenvattingen zonder spoilers"


def card_path(key: str) -> Path:
    return OG_DIR / f"{key}.jpg"


def ensure_cards(sports: list, clubs_by_sport: dict, log) -> None:
    jobs = []
    for sport in sports:
        jobs.append((sport["id"], sport["id"], sport["name"], DESIGN_DIR / "assets" / f"icon-{sport['id']}.png", False))
        for competition in sport["competitions"]:
            logo = SITE_SRC / "static" / "logos" / f"{competition['id']}-dark.png"
            if logo.exists():
                jobs.append((competition["id"], sport["id"], competition["name"], logo, True))
        for club in clubs_by_sport.get(sport["id"], []):
            team = club["team"]
            emblem = next((p for p in (team_large_file(team["id"]), team_file(team["id"])) if p.exists()), None)
            jobs.append((club_card_key(team), sport["id"], team["display"], emblem, True))
    missing = [job for job in jobs if not card_path(job[0]).exists()]
    if not missing:
        return
    renderer = CardRenderer()
    for key, sport_id, title, emblem, scale in missing:
        renderer.render(card_path(key), sport_id, title, emblem, scale)
    log(f"  link preview images: {len(missing)} created")


def club_card_key(team: dict) -> str:
    return "clubs/" + team_file(team["id"]).stem


class CardRenderer:
    def __init__(self):
        from PIL import ImageFont

        fonts = DESIGN_DIR / "fonts"
        self.bold = lambda size: ImageFont.truetype(str(fonts / "Inter-ExtraBold.ttf"), size)
        self.brand_font = self.bold(30)
        self.subtitle_font = ImageFont.truetype(str(fonts / "Inter-Regular.ttf"), 36)
        self.title_fonts = {size: self.bold(size) for size in TITLE_SIZES}
        self.initials_font = self.bold(104)

    def render(self, target: Path, sport_id: str, title: str, emblem: Path | None, scale: bool) -> None:
        from PIL import Image, ImageDraw

        assets = DESIGN_DIR / "assets"
        card = Image.open(assets / f"bg-{sport_id}.png").convert("RGBA")
        overlay = Image.new("RGBA", card.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        center = (PANEL_X + PANEL_SIZE / 2, PANEL_Y + PANEL_SIZE / 2)

        if emblem:
            image = Image.open(emblem).convert("RGBA")
            if scale:
                factor = EMBLEM_SIZE / max(image.size)
                image = image.resize((round(image.width * factor), round(image.height * factor)), Image.LANCZOS)
            overlay.alpha_composite(image, (round(center[0] - image.width / 2), round(center[1] - image.height / 2)))
        else:
            draw.text(center, initials(title), font=self.initials_font, fill=(255, 255, 255, 230), anchor="mm")

        size, lines = self.fit_title(draw, title)
        line_height = round(size * 1.04)
        mark = Image.open(assets / f"mark-{sport_id}.png").convert("RGBA")
        subtitle_height = 44
        total = mark.height + TITLE_GAP + line_height * len(lines) + SUBTITLE_GAP + subtitle_height
        y = round((HEIGHT - total) / 2)

        overlay.alpha_composite(mark, (TEXT_X, y))
        draw.text((TEXT_X + mark.width + MARK_GAP, y + mark.height / 2), "Recaps", font=self.brand_font, fill="white", anchor="lm")
        y += mark.height + TITLE_GAP
        for line in lines:
            draw.text((TEXT_X, y + line_height / 2), line, font=self.title_fonts[size], fill="white", anchor="lm")
            y += line_height
        y += SUBTITLE_GAP
        draw.text((TEXT_X, y + subtitle_height / 2), SUBTITLE, font=self.subtitle_font, fill=(255, 255, 255, 184), anchor="lm")

        target.parent.mkdir(parents=True, exist_ok=True)
        Image.alpha_composite(card, overlay).convert("RGB").save(target, "JPEG", quality=85, optimize=True, progressive=True)

    def fit_title(self, draw, title: str) -> tuple[int, list]:
        for size in TITLE_SIZES:
            lines = wrap(draw, title, self.title_fonts[size])
            fits = all(draw.textlength(line, font=self.title_fonts[size]) <= TEXT_WIDTH for line in lines)
            if fits and (len(lines) == 1 or (len(lines) == 2 and len(lines[-1]) > 4)):
                return size, lines
        return size, lines


def wrap(draw, text: str, font) -> list:
    lines = []
    for word in text.split():
        candidate = f"{lines[-1]} {word}" if lines else word
        if lines and draw.textlength(candidate, font=font) <= TEXT_WIDTH:
            lines[-1] = candidate
        else:
            lines.append(word)
    return lines


def initials(name: str) -> str:
    words = [w for w in name.replace("-", " ").split() if w[:1].isalpha()]
    return "".join(w[0] for w in words[:2]).upper()
