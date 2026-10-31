# CS2 HUD motion source — 2026-11-01 review

These files were decoded with the existing Source2Viewer CLI from the already
copied VPK members in `cs2_ui_reference_20261014`, outside the game installation.
These motion files do not require re-reading the game installation. The later
avatar-only read is recorded separately; no Steam/game process access was used.
`provenance.json` binds decoded content to the original compiled-member hashes.
The sound-event file is the exact `UI.KillCard.1` entry, not the entire sound bank.
Valve's original ownership remains unchanged; repository-owner redistribution
authorization is recorded in the parent UI asset pack.

## Source → consumer

| Source | Consumer / meaning |
| --- | --- |
| hudteamcounter.css `on-kill` | 300ms ease-out, 1.2→1 scale of observed kill flags |
| hudteamcounter.css `MoreKills` | Single flag and numeric count above five, not five flags plus a second row |
| hudhealthammocenter.css `.hud-HA__kill-flag.animate` | 200ms ease-in-out reversible card fan |
| same file `on-kill`, `on-kill-spotlight` | 700ms brightness/spotlight, 0/1/30/100% keyframes |
| hudhealthammocenter.xml `kill_extra.vsvg` | Preserve the first five cards, flash the extra/count card for later observed kills |
| killcard_event.vsndevts | Existing kill_doof_01 WAV, gain 0.6, pitch 1, no event delay/blocking |
| ../cs2_scoreboard_source/scoreboard.css | Existing 250ms row/cell curves and one-second numeric pulse; reversals sample the current curve |

The renderer still uses the existing RM combo window, evidence selection,
visibility, focus/mute/device preferences and compositor. These are RM
adaptations, not a simulation of CS rounds, Panorama's complete audio mixer or
its native engine's visibility timing. No camera shake or control output is added.
