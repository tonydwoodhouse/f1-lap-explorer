# F1 Lap Explorer

See who held their pace on the long runs. F1 Lap Explorer charts every lap of an F1 session, separates quali simulations from long runs, fits a trend line through each driver's long run, and ranks drivers by single-lap speed, race pace and tyre drop-off.

**[Try the live demo](https://tonydwoodhouse.github.io/f1-lap-explorer/)** with a sample session, or [download it](#run-it) to load any session from OpenF1.

![Switching between quali sims and long runs, filtering to the top four teams and showing only the trend lines](screenshots/demo.gif)

![Overview: top-three rankings, session picker and filters](screenshots/overview.png)

![Long-run trend lines for the top four teams, with lap dots and lines hidden](screenshots/trends.png)

## Run it

You need Python 3.8 or newer and an internet connection. There's nothing to install: it only uses Python's standard library.

1. Download this repo (**Code → Download ZIP**, then unzip) or `git clone` it.
2. In Terminal, go to the folder and run:

   ```sh
   python3 f1_lap_explorer.py
   ```

3. Your browser opens at `http://127.0.0.1:8765/`. Pick a session from the **Data** list.

Press **Ctrl+C** in Terminal to stop it. Use `--port 9000` to pick another port, or `--no-browser` to skip opening the browser.

On a Mac, if `python3` isn't found, install Apple's command line tools with `xcode-select --install`, or Python from [python.org](https://www.python.org/downloads/).

## What it shows

- **Every lap, by driver.** Each dot is a lap: the centre is the team colour, the ring is the tyre (soft red, medium yellow, hard white). A dashed line marks the team's second driver.
- **A lap-range filter in percent.** Two handles set which laps show, measured from each driver's own best lap. Presets: *Quali sims* (0–2%), *Long runs* (3–8%), *Both / race* (0–8%). The range sets itself when you pick a session: practice 3–8%, qualifying 0–2%, race 0–8%.
- **Trend lines.** For each driver, the longest run of four or more laps on one tyre inside the range (one skipped lap allowed), with a straight-line fit through it.
- **Top three rankings.** Fastest laps (with the percentage gap to P1), best race pace (long-run trend average) and least tyre wear (trend drop-off per lap).
- **Combined sessions.** Click **Combine sessions** to merge a weekend's practice (and sprint) sessions. Each driver is ranked within each session by their long-run gap to that session's best, then the gaps are averaged with a weight per session (FP2 ×2 by default, or the Sprint on sprint weekends), so track evolution between sessions doesn't skew the result. The chart shows the sessions side by side.
- **OpenF1's live window.** Free access closes from 30 minutes before a session to 30 minutes after it. The app warns you before it closes, says when it reopens, and pauses auto-refresh in between.
- **Filters.** By tyre, by team group (top four, midfield, back) or by driver. All three rankings follow them.
- **A long-run table** with each driver's stint, average and drop-off.
- **Fuel correction.** Cars get lighter as they burn fuel, which hides tyre wear. Add a correction in seconds per lap to add it back.
- **Y-axis** as lap time or as percent off each driver's best.
- **Auto-refresh** every minute, and **Load another session** to paste your own CSV (`lap,driver,compound,time`).

Race pace compares averages from runs on different tyres and fuel loads, so check the tyre dot next to each name before reading too much into it.

## Data

Session data comes from [OpenF1](https://openf1.org), a free, community-run API. Its free tier publishes a session's data after the session ends (usually within about half an hour); data during a live session needs a paid OpenF1 account. The app spaces out its requests and retries when OpenF1 asks it to slow down.

OpenF1 refuses free requests while any session is live, so the app saves every session it downloads in a `cache` folder beside the script. Finished sessions load from there without asking OpenF1 again, and anything you've loaded before stays available during a live session or offline.

When the local server isn't running (on the [live demo](https://tonydwoodhouse.github.io/f1-lap-explorer/), or if you open `index.html` directly), the page shows a built-in sample: 2026 Abu Dhabi Grand Prix, Practice 2. Everything else works on the sample, including pasting your own CSV.

Out-laps from the pit exit have no lap time, so a session's first timed lap is usually lap 2.

## Files

- `f1_lap_explorer.py`: a small local web server that serves the page and fetches data from OpenF1.
- `index.html`: the explorer itself. It loads Chart.js and its font from public CDNs.

This project isn't affiliated with Formula 1, the FIA, any team or OpenF1. Team colours are used only to tell drivers apart.

## Licence

MIT. See [LICENSE](LICENSE).
