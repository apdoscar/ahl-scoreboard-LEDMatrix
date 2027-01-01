# AHL Scoreboard

AHL games only: live scores with period and clock, recent results (FINAL, F/OT, F/SO)
and upcoming games in your LEDMatrix time zone. Away team is on the left, home on the right.

## Screens
`ahl_scoreboard_live`, `ahl_scoreboard_recent`, `ahl_scoreboard_upcoming`

## Settings
- **Favorite teams**: code, city or nickname (for example `HER`, `Hershey`, `Bears`)
- **Favorites only**: hide other games
- **Live priority**: live games take over the rotation (favorites only, if you set any)
- Turn each screen on or off; set logos, days back and ahead, games per screen and timing

## Data
HockeyTech scorebar feed, the one behind the AHL's website. It is not a published API,
so it can change or stop without notice. The key is a public one; replace it in the
advanced settings if the feed rejects it.

## Date and records
Each game shows its date in your time zone. Records run along the bottom (away left, home right)
as W-L-OTL-SOL. Narrow panels combine OTL and SOL: W-L-(OTL+SOL). Both can be turned off.
