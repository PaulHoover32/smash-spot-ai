# Smash Spot AI: Sleeper league plugin for Claude

Ask Claude how your Sleeper fantasy league is really doing, and who to start. Smash Spot AI reads
your league live from Sleeper and adds what Sleeper doesn't give you: IDP (defensive player)
projections scored in your league's own settings, weekly usage numbers for every player, and
all-time history for a league that started on Fleaflicker.

## What it does

### League standings and luck
Works as soon as the plugin is installed, with no connector needed.
- **All-play standings:** each team's record if it played every other team every week, so you can
  see who's good and who's been lucky.
- **Luck and power rankings:** actual wins against all-play wins, and points for and against.
- **Weekly finishes:** where each team ranked every week.
- **Player points per start** and **lineup what-ifs:** what your score would have been with a
  different lineup in a given week.

### League history across Sleeper and Fleaflicker
Works without the connector. For a league that moved from Fleaflicker to Sleeper, Claude joins
every season from both sites.
- **All-time standings:** regular-season record, points, all-play and luck by manager, across sites.
- **Head-to-head, champions and records:** every rivalry (regular season and playoffs apart),
  every title, the highest scores and biggest blowouts.
- **Player history:** a manager's best players and points per start, from old box scores.
- Claude asks you to confirm which Fleaflicker and Sleeper accounts are the same person, and offers
  a file to keep so later questions only fetch new weeks.

### IDP projections in your league's scoring
Needs the connector (install step 3). Every defender's week is simulated 2,000 times and each game
is scored in your league's settings, so you get a floor, a ceiling and the odds of a big play, not
just one number.
- **Start/sit:** the best IDP lineup for your team this week, with lock times and Questionable
  players flagged.
- **Compare players:** up to six defenders side by side.
- **Free agents:** unrostered IDPs who'd beat someone in your lineup. Check your waivers before
  claiming.
- **IDP matchup:** the chance your IDP starters outscore your opponent's this week.
- **Role alerts:** snap-share jumps and drops on your roster, and every-down risers on waivers.
- **Stats history:** any defender's seasons, game logs and career totals since 2015.

These also work for a league that's on Fleaflicker now: give Claude your Fleaflicker league link.
Free agents come from Fleaflicker's own free-agent list for your league, and players who need a
waiver claim are marked. A league that moved from Fleaflicker to Sleeper is read from Sleeper.

### Player usage for every position
Needs the connector. Updated weekly from public NFL data, for any player by name or by NFL team.
- **Receivers and tight ends:** snap share, targets, target share, air yards, aDOT, WOPR, red-zone
  targets, separation and yards after catch over expected.
- **Running backs:** carries, rush share, red-zone and goal-line carries, and rush yards over
  expected.
- **Quarterbacks:** EPA per dropback, scrambles, time to throw and completion % over expected.
- **Defenders:** snap share, tackles, tackle share, sacks, QB hits, tackles for loss, passes
  defended, and base vs nickel roles.
- **Team context:** plays per game and pass rate over expected, to spot game script.

## Install (about 2 minutes)

On claude.ai in a browser (it then works in the Claude desktop and mobile apps too):

1. Open **Customize > Plugins** (or go to claude.ai/customize/plugins).
2. Click **Add > Add marketplace**, enter `PaulHoover32/smash-spot-ai`, then add the
   **smash-spot-ai** plugin.
3. On the plugin's page, click **Connect** next to **smash-spot-ai**, then **Finish setup**. This turns
   on the IDP projections and player usage. The standings work without it.
4. Start a new chat and paste:

   > Show my Sleeper league's all-play standings and luck. My Sleeper username (or league ID) is ___.

Your league ID is the long number in your league's URL: `sleeper.com/leagues/<league_id>`. For a
league on Fleaflicker, paste its link instead: `fleaflicker.com/nfl/leagues/<league_id>`.

If you added an earlier version as an uploaded zip, or installed it under its old name
(sleeper-league), remove that one first so the two don't compete.

## Optional: faster answers

Claude reads your league from Sleeper's public API. If it says Sleeper is blocked, it falls back to
a slower web fetch and still answers. To let it fetch directly, allow `api.sleeper.app` in
**Settings > Capabilities** (allowed domains), then start a new chat. For league history, also
allow `www.fleaflicker.com` (and `obqrytnnrjikpunnpbvf.supabase.co` for player history).

## Things to ask

League:
- "Who's been the unluckiest team this season? Show the all-play table."
- "Power rank my league and tell me who's a fraud."
- "What if I'd started my bench RB in week 9?"

History (paste your Fleaflicker league link too):
- "Our league started on Fleaflicker. Show the all-time standings across both sites."
- "Who has the best head-to-head record against me, all-time?"
- "List every champion and the biggest blowout ever."

IDP:
- "Who should I start at DL this week?"
- "Compare Roquan Smith and Fred Warner for this week in my league."
- "Any free-agent linebackers better than my LB2?"
- "What are my odds of winning the IDP matchup this week?"

Usage:
- "Has my LB's snap share changed over the last 4 games?"
- "Which receivers on my roster are losing targets?"
- "Who's getting the goal-line work in Detroit?"

## Good to know

- Your league data is fetched when you ask and isn't stored anywhere. A history file is only
  saved if you download it.
- League history, and IDP projections for a league on Fleaflicker, need a public Fleaflicker league.
- Projections are statistical estimates with a floor and ceiling, not a guarantee, and not betting
  advice.
- Projections cover IDP slots (DL, LB, DB). Usage numbers cover every position.
- To run the helper script yourself: Python 3.9 or newer, standard library only.
  `python3 smash-spot-ai/skills/sleeper-team-report/scripts/sleeper.py <league_id>`

Stuck? Ask in your league chat or open an issue on this repo.

Player usage comes from [nflverse](https://nflverse.com) (CC-BY 4.0). MIT licensed.
