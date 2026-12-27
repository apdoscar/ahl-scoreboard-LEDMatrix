import logging
from pathlib import Path
from typing import Any, Dict

from hockey import HockeyLive
from hockeytech_managers import BaseHockeyTechManager
from sports import SportsRecent, SportsUpcoming


#: AHL crests live in the plugin tree (not core assets/sports). Missing files
#: are downloaded here from the HockeyTech scorebar logo URL.
AHL_LOGO_DIR = Path(__file__).resolve().parent / "assets" / "ahl_logos"


class BaseAHLManager(BaseHockeyTechManager):
    """Base class for American Hockey League managers (HockeyTech feed)."""

    def __init__(
        self,
        config: Dict[str, Any],
        display_manager,
        cache_manager,
    ):
        self.logger = logging.getLogger("AHL")
        super().__init__(
            config=config,
            display_manager=display_manager,
            cache_manager=cache_manager,
            logger=self.logger,
            sport_key="ahl",
        )
        # Override whatever core LogoDownloader mapped for sport_key "ahl"
        # (assets/sports/ahl_logos) so logos always resolve under the plugin.
        self.logo_dir = AHL_LOGO_DIR
        try:
            self.logo_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.logger.warning("Could not create AHL logo dir %s: %s", self.logo_dir, e)
        self.logger.info(
            f"Initialized AHL manager with display dimensions: {self.display_width}x{self.display_height}"
        )
        self.logger.info(f"Logo directory: {self.logo_dir}")


class AHLLiveManager(BaseAHLManager, HockeyLive):
    """Manager for live AHL games."""

    def __init__(
        self,
        config: Dict[str, Any],
        display_manager,
        cache_manager,
    ):
        super().__init__(config, display_manager, cache_manager)
        self.logger = logging.getLogger("AHLLiveManager")

        if self.test_mode:
            self.current_game = {
                "id": "ahl-test",
                "home_abbr": "ROC",
                "away_abbr": "UTC",
                "home_score": "3",
                "away_score": "2",
                "period": 2,
                "period_text": "P2",
                "home_id": "323",
                "away_id": "390",
                "clock": "12:34",
                "home_logo_path": Path(self.logo_dir, "ROC.png"),
                "away_logo_path": Path(self.logo_dir, "UTC.png"),
                "game_time": "7:00 PM",
                "game_date": "Oct 9",
                "is_live": True,
                "is_final": False,
                "is_upcoming": False,
            }
            self.live_games = [self.current_game]
            self.logger.info("Initialized AHLLiveManager with test game: UTC vs ROC")
        else:
            self.logger.info("Initialized AHLLiveManager in live mode")


class AHLRecentManager(BaseAHLManager, SportsRecent):
    """Manager for recently completed AHL games."""

    def __init__(
        self,
        config: Dict[str, Any],
        display_manager,
        cache_manager,
    ):
        super().__init__(config, display_manager, cache_manager)
        self.logger = logging.getLogger("AHLRecentManager")
        self.logger.info(
            f"Initialized AHLRecentManager with {len(self.favorite_teams)} favorite teams"
        )


class AHLUpcomingManager(BaseAHLManager, SportsUpcoming):
    """Manager for upcoming AHL games."""

    def __init__(
        self,
        config: Dict[str, Any],
        display_manager,
        cache_manager,
    ):
        super().__init__(config, display_manager, cache_manager)
        self.logger = logging.getLogger("AHLUpcomingManager")
        self.logger.info(
            f"Initialized AHLUpcomingManager with {len(self.favorite_teams)} favorite teams"
        )
