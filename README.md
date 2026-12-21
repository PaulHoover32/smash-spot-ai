# Smash Spot AI: Sleeper league plugin for Claude

Ask Claude how your Sleeper fantasy league is really doing: all-play standings, luck, power
rankings, weekly finishes, lineup what-ifs, player usage (snaps, targets, pass rush, base and
nickel roles) and IDP start/sit projections in your league's own scoring.

## Install (about 2 minutes)

On claude.ai in a browser (it then works in the Claude apps too):

1. Open **Customize > Plugins** (or go to claude.ai/customize/plugins).
2. Click **Add > Add marketplace**, enter `PaulHoover32/smash-spot-ai`, then add the
   **smash-spot-ai** plugin.
3. On the plugin's page, click **Connect** next to **smash-spot-ai**, then **Finish setup**. This turns
   on the IDP projections and player usage. The standings work without it.
4. Start a new chat and paste:

   > Show my Sleeper league's all-play standings and luck. My Sleeper username (or league ID) is ___.

If you added an earlier version of this skill as an uploaded zip, remove that one first so the two
don't compete.

## Optional: faster answers

Claude reads your league from Sleeper's public API. If it says Sleeper is blocked, it falls back to
a slower web fetch and still answers. To let it fetch directly, allow `api.sleeper.app` in
**Settings > Capabilities** (allowed domains), then start a new chat.

## Things to ask

- "Who's been the unluckiest team this season? Show the all-play table."
- "Who should I start at DL this week?"
- "Has my LB's snap share changed over the last 4 games?"
- "What if I'd started my bench RB in week 9?"

## Good to know

- Your league data is fetched when you ask and isn't stored anywhere.
- Projections are statistical estimates with a floor and ceiling, not a guarantee.
- To run the helper script yourself: Python 3.9 or newer, standard library only.
  `python3 smash-spot-ai/skills/sleeper-team-report/scripts/sleeper.py <league_id>`

Stuck? Ask in your league chat or open an issue on this repo.

Player usage comes from [nflverse](https://nflverse.com) (CC-BY 4.0). MIT licensed.
