# Recaps

A static site that links to YouTube match recaps without spoiling the result. It shows the full
schedule for each competition and season and fills in the recaps as they appear. Scores, standings
and video titles are never shown.

## Setup (once)

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

A YouTube Data API v3 key is needed in the `YOUTUBE_API_KEY` environment variable. It is free:
create a Google Cloud project, enable the YouTube Data API v3 and create an API key restricted to
that API. The default quota of 10,000 units a day is far more than an update uses.

## Updating the site

```sh
.venv/bin/python -m recaps all      # update + build
git add -A && git commit -m "Update" && git push
```

Or with make: `make update`, then `make publish`. Run `make` to list all targets. `ONLY=eredivisie`
and `ARGS='--skip-fixtures'` are passed through, and `make run` serves `docs/` locally.

`all` runs these two steps, which you can also run separately:

- `update`: fetches the fixtures, lists new uploads on the configured YouTube channels and matches them to
  matches or sessions. It finishes with a report (also saved in `data/report.txt`) that lists:
  - matches played more than 30 hours ago that have no recap yet,
  - recap-like uploads that matched nothing. These usually point to a missing team alias.
- `build`: renders `docs/`, which GitHub Pages serves.

Useful flags for `update`:

| Flag | Effect |
|---|---|
| `--only eredivisie` | limit to one sport or competition id |
| `--skip-fixtures` | reuse the stored schedule |
| `--skip-youtube` | re-match the already listed uploads without fetching new ones (for example after editing `teams.yaml`) |
| `--full-rescan` | list channel uploads deeply again (needed after adding a competition to an existing channel) |

## Fixing a missed or wrong match

1. Recap title uses a different team name: add an alias in `config/teams.yaml`, then run
   `update --skip-youtube`.
2. One-off cases: add the video to `pin` or `ignore` in `config/overrides.yaml`. Event ids are in
   `data/<sport>/<competition>/<season>.json`.

## How it works

| Part | Where |
|---|---|
| Competitions, seasons, channels, source priority | `config/competitions.yaml` |
| Dutch team names and title aliases | `config/teams.yaml` |
| Fixture providers: ESPN public JSON (football), Jolpica (F1) | `recaps/fixtures/` |
| YouTube channel listing and video metadata (YouTube Data API), cached in `data/youtube/` | `recaps/youtube.py` |
| Title matchers per sport | `recaps/matchers/` |
| Generated schedules with matched videos | `data/<sport>/<competition>/<season>.json` |
| Club logos and national flags (ESPN, 64 px and a 256 px dark-mode variant), F1 country flags (flagcdn.com), downloaded once by `update` | `data/logos/` |
| Templates, CSS, JS | `site_src/` |
| Link preview images (Open Graph) for every club, competition and sport, made by `build` | `data/og/`, generator `recaps/og.py`, design in `site_src/og/` |

The YouTube titles are only kept in `data/youtube/`. The published site (`docs/`) contains just the
video ids.

### Source choice

Every recap opens on youtube.com in a new tab, where the video title is visible. For each match the
main button links to the first video from a channel with `neutral_titles`, then follows the order of
`sources`. Other videos are shown as small alternative buttons.

| Channel | Used for | Titles |
|---|---|---|
| NOS Sport | Eredivisie, Nations League (Oranje) | neutral |
| ESPN NL | Keuken Kampioen Divisie, KNVB Beker, Eredivisie (fallback) | spoilers |
| Ziggo Sport | Champions League, Conference League, LaLiga, Serie A, Nations League | spoilers |
| Viaplay Sport | Premier League, Bundesliga, Ligue 1, Formule 1 | spoilers |
| FORMULA 1 | Formule 1 (English) | neutral |

### Nieuw (start page)

`index.html` shows recent and upcoming recaps from all competitions as cards: one card per
competition and round (a weekend from Friday to Monday or a midweek from Tuesday to Thursday), and
one per Formula 1 weekend. The browser sorts the cards into sections based on the clock and on which recaps
you have opened:

| Section | Cards |
|---|---|
| (top, no heading) | recaps you have not opened yet, the newest less than 5 days old |
| Onderweg | round in progress or recaps still expected |
| Binnenkort | rounds starting within 7 days |
| Eerder | recaps you have not opened yet, older than 5 days, collapsed |
| Gezien | every available recap opened, collapsed |

The build includes rounds from 21 days back to 8 days ahead.

### Following

Every competition page, the Formula 1 page and every club page has a **Volgen** button; the
competitions page has a star per competition and the clubs overview a star per club. **Nieuw** shows followed competitions (all by
default) and, from other competitions, the matches of followed clubs.

### Competitions, clubs and navigation

The top bar has three tabs: **Nieuw**, **Competities** and **Clubs**. `competities.html` lists
all competitions grouped by their `group` in `config/competitions.yaml` (Nationaal or
Internationaal), with a search box, the next match, the follow star and, for a competition with a
`country`, its flag. `update` downloads those flags. Groups appear in the order they are first used, and the order of the
`competitions` lists sets the order everywhere else. Logos are
`site_src/static/logos/<competition id>.png`, with a `-dark.png` variant for dark mode.

The Formula 1 page (`f1/index.html`) shows the last and next weekend, the season progress and a
calendar grid that marks each GP as upcoming, available (▶) or watched (✓).

Every team name links to its club page, `voetbal/clubs/<name>.html`, which lists all its matches
across competitions and seasons by month, with cards for the last recap and the next match.
`voetbal/clubs/index.html` lists all clubs with a search box, under every competition they play
in. A competition's optional `short` name is used on club pages.

Everything that depends on the current time is computed in the browser, so the pages stay correct
between updates.

### Watched recaps

Watched recaps are marked ✓. This, followed competitions and clubs, and the light or dark theme
choice are remembered in the browser's localStorage.

## Adding things

- **New season**: add it to `seasons` in `config/competitions.yaml`.
- **New football competition covered by ESPN**: add an entry with:
  - the ESPN league slug (e.g. `esp.1`, `ger.1`, `uefa.europa`),
  - title `keywords`,
  - `sources`.

  Its place in the list is its place everywhere on the site. Then run `update --full-rescan` if it
  reuses an already cached channel. Give it a `group` for the competitions page, and add its logo: the scoreboard API's `leagues[0].logos` lists a light and a dark
  version.
- **New channel**: add it under `channels`, with a `short` name for the play buttons. The YouTube id is the `UC...` id of the channel page.
- **New sport**: add a fixture provider in `recaps/fixtures/`, a matcher in
  `recaps/matchers/`, and a `sports` entry.

### Link previews

Every page has Open Graph tags, so WhatsApp, Signal and Slack show a title, a description and an
image. `build` makes a 1200×630 JPEG card for every club, competition and sport that has none yet in
`data/og/` (`clubs/<team id>.jpg`, `<competition id>.jpg`, `<sport id>.jpg`), so new clubs get one on
the next update. A card shows the club logo (or the club's initials), competition logo or sport icon
next to the name. Cards stay under 60 KB; WhatsApp skips images over about 300 KB. The absolute
image URLs use `site.url` from `config/competitions.yaml`.

The generator (`recaps/og.py`, using Pillow) draws on fixed design parts in `site_src/og/`: the
background with the glass panel, the brand mark and the sport icons in `assets/`, and the Inter font
(SIL Open Font License) in `fonts/`. The parts in `assets/` were rendered from `site_src/og/card.html`
in a browser at 1200×630. After changing the design, delete `data/og/` and run `make build` to
remake all cards.

## Previewing locally

```sh
make run   # then open http://localhost:8000
```

## Updating on GitHub Actions

`.github/workflows/update.yml` runs `make update` every hour at 17 minutes past and pushes the changes
to `data/` and `docs/`, which republishes the site. Runs that only change timestamps are not
committed, so the "Bijgewerkt" time on the site is the time of the last real change. That time is
kept in `docs/updated.json` and filled into every page's footer by `app.js`, so an update only
changes the pages whose content changed. Start a run by hand
under Actions → Update → Run workflow. The update report is shown on the run's summary page.

The API key comes from the repository secret `YOUTUBE_API_KEY`. The API also returns videos that
are only viewable in the Netherlands, which YouTube's own pages hide from GitHub's servers.

## Hosting on GitHub Pages

Push the repository to GitHub. Then go to Settings → Pages → Deploy from branch, and pick `main` with
the `/docs` folder.

## Notes

- `make venv` recreates `.venv` with `python3` and the latest packages; use
  `make venv PYTHON=python3.12` to pick a specific interpreter.
- ESPN's JSON API is public but unofficial.
