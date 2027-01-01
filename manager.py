"""AHL Scoreboard -- live, recent and upcoming AHL games from the HockeyTech feed."""

import time
from datetime import datetime, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

import requests
from PIL import Image

from src.adaptive_layout import LADDER_ARCADE
from src.common.api_helper import APIHelper
from src.plugin_system.base_plugin import BasePlugin

API_URL = "https://lscluster.hockeytech.com/feed/index.php"
DEFAULT_KEY = "50c2cd9b5e18e390"
MAX_STALE_SECONDS = 6 * 3600   # schedules and results stay useful this long
MAX_LIVE_AGE = 300             # never show a "live" score older than this
GREY = (150, 150, 150)
YELLOW = (255, 200, 0)
GREEN = (0, 220, 0)
RED = (255, 60, 60)


def _number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


class AHLScoreboardPlugin(BasePlugin):

    def __init__(self, plugin_id, config, display_manager, cache_manager, plugin_manager):
        super().__init__(plugin_id, config, display_manager, cache_manager, plugin_manager)
        self.api = APIHelper(default_timeout=10, max_retries=2, logger=self.logger)
        self.data = None    # {"games": [...], "fetched": epoch}; replaced whole
        self.logos = {}     # url -> PIL image
        self.cursor = {}    # screen -> (index, time it was first shown)
        self._load_config()

    # ---- settings ---------------------------------------------------------

    def _load_config(self):
        c = self.config
        self.favorites = {str(t).strip().lower() for t in c.get("favorite_teams", []) if str(t).strip()}
        # List order decides whose result counts when two favorites play each other.
        self.favorite_order = [str(t).strip().lower() for t in c.get("favorite_teams", [])
                               if str(t).strip()]
        self.favorites_only = c.get("favorites_only", False)
        self.show = {name: c.get(f"show_{name}", True) for name in ("live", "recent", "upcoming")}
        self.show_logos = c.get("show_logos", True)
        self.show_date = c.get("show_date", True)
        self.show_records = c.get("show_records", True)
        self.days_back = c.get("days_back", 3)
        self.days_ahead = c.get("days_ahead", 7)
        self.max_games = c.get("max_games", 6)
        self.game_duration = c.get("game_duration", 8)
        self.update_interval = c.get("update_interval", 300)
        self.live_interval = c.get("live_update_interval", 30)
        self.api_key = str(c.get("api_key", "") or DEFAULT_KEY).strip()

    def on_config_change(self, new_config):
        super().on_config_change(new_config)
        old = self._cache_key()
        self._load_config()
        self.cursor = {}
        if self._cache_key() != old:
            self.data = None

    def _cache_key(self):
        return f"{self.plugin_id}_v2_{self.days_back}_{self.days_ahead}_{self.api_key}"

    # ---- data -------------------------------------------------------------

    def get_update_interval(self):
        if self.data is None:
            return 60
        soon = datetime.now(ZoneInfo("UTC")) + timedelta(minutes=10)
        for game in self.data["games"]:
            starting = game["state"] == "upcoming" and game["start"] and \
                datetime.fromisoformat(game["start"]) <= soon
            if game["state"] == "live" or starting:
                return self.live_interval
        return self.update_interval

    def update(self):
        key = self._cache_key()
        fresh = self._fetch()
        if fresh is not None:
            data = {"games": fresh, "fetched": time.time()}
            self.cache_manager.set(key, data)
        else:
            data = self.cache_manager.get(key, max_age=MAX_STALE_SECONDS)
        if data is not None and self.show_logos:
            self._load_logos(data["games"])
        self.data = data

    def _fetch(self):
        answer = self.api.get(API_URL, params={
            "feed": "modulekit", "view": "scorebar", "client_code": "ahl",
            "key": self.api_key, "fmt": "json", "lang": "en",
            "numberofdaysback": self.days_back, "numberofdaysahead": self.days_ahead})
        try:
            rows = answer["SiteKit"]["Scorebar"]
            games = [g for g in (self._parse(row) for row in rows) if g]
        except (KeyError, TypeError, AttributeError):
            self.logger.warning("No usable answer from the AHL feed (check the HockeyTech key)")
            return None
        return games

    def _parse(self, row):
        status = str(row.get("GameStatus", ""))
        text = str(row.get("GameStatusStringLong") or row.get("GameStatusString") or "")
        if any(word in text.lower() for word in ("postpon", "cancel")):
            return None
        state = {"1": "upcoming", "2": "live", "3": "recent", "4": "recent"}.get(status)
        if state is None:
            return None
        start = None
        try:
            start = datetime.fromisoformat(str(row["GameDateISO8601"]).replace("Z", "+00:00"))
            if start.tzinfo is None:
                start = None
        except (KeyError, ValueError):
            pass

        def team(side):
            return {
                "code": str(row.get(f"{side}Code") or "?"),
                "city": str(row.get(f"{side}City") or ""),
                "nickname": str(row.get(f"{side}Nickname") or ""),
                "logo": str(row.get(f"{side}Logo") or ""),
                "goals": _number(row.get(f"{side}Goals")),
                # wins, regulation losses, overtime losses, shootout losses
                "record": [_number(row.get(f"{side}{name}")) for name in
                           ("Wins", "RegulationLosses", "OTLosses", "ShootoutLosses")]
                          if str(row.get(f"{side}Wins", "")).isdigit() else None,
            }

        return {
            "state": state,
            "start": start.isoformat() if start else None,
            "date": str(row.get("Date") or ""),
            "away": team("Visitor"),
            "home": team("Home"),
            "period": str(row.get("PeriodNameShort") or row.get("Period") or ""),
            "clock": str(row.get("GameClock") or ""),
            "intermission": str(row.get("Intermission") or "") == "1",
            "status_text": text,
        }

    def _load_logos(self, games):
        for game in games:
            for side in ("away", "home"):
                url = game[side]["logo"]
                if not url.startswith("http") or url in self.logos:
                    continue
                try:
                    reply = requests.get(url, timeout=5)
                    reply.raise_for_status()
                    self.logos[url] = Image.open(BytesIO(reply.content)).convert("RGBA")
                except (requests.RequestException, OSError, ValueError) as error:
                    self.logger.warning("Logo failed for %s: %s", game[side]["code"], error)

    # ---- choosing games ---------------------------------------------------

    def _result_color(self, game):
        """Green if the favorite won, red if it lost, yellow for a tie or no favorite."""
        for favorite in self.favorite_order:
            for side, other in (("away", "home"), ("home", "away")):
                t = game[side]
                names = (t["code"], t["city"], t["nickname"], f"{t['city']} {t['nickname']}")
                if favorite in (n.lower() for n in names):
                    ours, theirs = t["goals"], game[other]["goals"]
                    return GREEN if ours > theirs else RED if ours < theirs else YELLOW
        return YELLOW

    def _is_favorite(self, game):
        names = set()
        for side in ("away", "home"):
            t = game[side]
            names.update(v.lower() for v in (t["code"], t["city"], t["nickname"],
                                             f"{t['city']} {t['nickname']}") if v.strip())
        return bool(names & self.favorites)

    def _games(self, state):
        data = self.data
        if data is None or not self.show.get(state):
            return []
        if state == "live" and time.time() - data["fetched"] > MAX_LIVE_AGE:
            return []
        games = [g for g in data["games"] if g["state"] == state]
        if self.favorites_only and self.favorites:
            games = [g for g in games if self._is_favorite(g)]
        # Newest results first, soonest upcoming games first, favorites ahead of all.
        games.sort(key=lambda g: datetime.fromisoformat(g["start"]).timestamp() if g["start"] else 0,
                   reverse=state == "recent")
        games.sort(key=lambda g: not self._is_favorite(g))
        return games[:self.max_games]

    def has_live_content(self):
        games = self._games("live")
        if self.favorites:
            games = [g for g in games if self._is_favorite(g)]
        return bool(games)

    def _pick(self, state, games):
        now = time.monotonic()
        index, since = self.cursor.get(state, (0, now))
        if now - since >= self.game_duration:
            index, since = index + 1, now
        self.cursor[state] = (index, since)
        return games[index % len(games)]

    # ---- drawing ----------------------------------------------------------

    def _zone(self):
        try:
            return ZoneInfo(self.global_config.get("timezone") or "UTC")
        except (KeyError, ValueError, OSError):
            return ZoneInfo("UTC")

    def _date_text(self, game, width):
        if not game["start"]:
            return game["date"] or "TBD"
        start = datetime.fromisoformat(game["start"]).astimezone(self._zone())
        day = f"{start.month}/{start.day}"
        return f"{start:%a} {day}".upper() if width >= 32 else day

    def _lines(self, game):
        """(main text, its color, status text, its color, ladder for main)"""
        score = f"{game['away']['goals']}-{game['home']['goals']}"
        if game["state"] == "live":
            period = game["period"]
            status = f"INT {period}" if game["intermission"] else f"{period} {game['clock']}".strip()
            return score, YELLOW, status, RED, LADDER_ARCADE
        if game["state"] == "recent":
            extra = game["status_text"].upper()
            final = "F/SO" if "SO" in extra.split() or "SHOOTOUT" in extra or "(SO)" in extra \
                else "F/OT" if "OT" in extra else "FINAL"
            return score, self._result_color(game), final, GREY, LADDER_ARCADE
        if not game["start"]:
            return game["status_text"] or "TBD", YELLOW, "AT", GREY, None
        start = datetime.fromisoformat(game["start"]).astimezone(self._zone())
        clock = f"{start.hour % 12 or 12}:{start.minute:02d}{'P' if start.hour >= 12 else 'A'}"
        return clock, YELLOW, "AT", GREY, None

    def _record_text(self, team, width):
        record = team.get("record")
        if not record:
            return ""
        wins, losses, ot, so = record
        full = f"{wins}-{losses}-{ot}-{so}"
        # Narrow panels: combine overtime and shootout losses.
        return full if width >= 4 * len(full) else f"{wins}-{losses}-{ot + so}"

    def _draw_team(self, team, region):
        logo = self.logos.get(team["logo"]) if self.show_logos else None
        if logo is None:
            self.draw_fit(team["code"], region)
            return
        self.draw_image(logo, region, mode="contain", crop_to_ink=True, cache_key=team["logo"])

    def display(self, force_clear=False, display_mode=None):
        if display_mode:
            states = [display_mode.rsplit("_", 1)[-1]]
        else:
            states = ["live", "recent", "upcoming"]
        for state in states:
            games = self._games(state)
            if games:
                break
        else:
            return False

        game = self._pick(state, games)
        if force_clear:
            self.display_manager.clear()
        width, height = self.display_manager.width, self.display_manager.height
        self.display_manager.draw.rectangle((0, 0, width - 1, height - 1), fill=(0, 0, 0))

        area = self.layout.bounds
        # Logo columns: as wide as the panel height, but leave 24+ px for the middle.
        side = max(8, min(height, int(width * 0.36), (width - 26) // 2))
        middle_width = width - 2 * side - 2
        records = self.show_records and (game["away"].get("record") or game["home"].get("record"))
        row = 6 if height < 48 else 7      # a short row keeps the record font small
        # Wide panels fit the records between the logos, so logos get the full height.
        between = records and middle_width >= 56

        below = None
        if records and not between:
            below = area.bottom_band(row)
            area = area.top_band(area.h - row)
        left, middle, right = area.split_h(side, middle_width, side, gap=1)
        self._draw_team(game["away"], left)
        self._draw_team(game["home"], right)
        if between:
            below = middle.bottom_band(row)
            middle = middle.top_band(middle.h - row - 1)
        if below:
            away_box, home_box = below.split_h(1, 1, gap=2)
            self.draw_fit(self._record_text(game["away"], away_box.w), away_box, color=GREY, align="left")
            self.draw_fit(self._record_text(game["home"], home_box.w), home_box, color=GREY, align="right")

        main, main_color, status, status_color, ladder = self._lines(game)
        if self.show_date:
            top, center, bottom = middle.split_v(3, 4, 3, gap=1)
            self.draw_fit(self._date_text(game, middle.w), top, color=GREY)
        else:
            center, bottom = middle.split_v(1, 1, gap=2)
        self.draw_fit(main, center, color=main_color, ladder=ladder)
        self.draw_fit(status, bottom, color=status_color)

        self.display_manager.update_display()
        return True
