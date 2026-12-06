# 814 NAS Flying Tigers · Merlin Mk2 Crew Gaze

A browser viewer for Pupil Labs Neon eye-tracking recordings from Merlin Mk2 crews of 814 Naval Air Squadron, RNAS Culdrose. It plays the pilot's and the aircrewman's onboard views side by side on one clock, draws where each person is looking, explains it in plain English, and produces a downloadable debrief with training notes.

Designed by Dr Jonathan Rhodes with 814 Naval Air Squadron, the Flying Tigers, RNAS Culdrose.

## Quick start

1. Double-click `Open_Sortie_Viewer.command` (or run `python3 tools/serve.py` in this folder). If an older copy of the viewer is still running, it is replaced so the latest version is served.
2. Your browser opens at http://localhost:8814. Leave the Terminal window open while you use it; close it to stop.

The small local server lets the browser jump around inside the large scene videos. Opening `index.html` directly also works, but seeking is slower and the cockpit image may not download.

## What is in it

- **Squadrons:** the first page lists the Royal Navy's Merlin squadrons under the Royal Navy logo: 814, 820 and 824 (Merlin Mk2, RNAS Culdrose) and 845 and 846 (Commando Merlin Mk4, RNAS Yeovilton). Clicking a badge flies it into place and opens that squadron's page.
- **Squadron page:** the squadron's badge, motto and colours, and two routes: Simulation (in development) and Sortie. Each squadron has its own page transition (814 claws, 820 waves, 824 a wingbeat, 845 a dragonfly's dart, 846 a sword stroke). **All squadrons** goes back. The recordings, analysis, scoring and debrief are the same for every squadron; recordings loaded under one squadron are cleared when another is chosen, and the sortie built on this computer by `tools/build_sortie.py` is offered under 814.
- **Load sortie:** the first step of Sortie. Sorties already built on this computer appear as cards at the top (for example *Sortie 01 · Vessel transfer* and *Sortie 02 · Cliff and island insertion*); click one to open it. Or drop the pilot's and the aircrewman's Neon export folders on their cards (or one folder holding both) and press **Analyse and open sortie**. Everything is read in the browser; nothing is uploaded.
- **Sortie:** start lights, then both onboard views in sync. Live gaze, fixations and scan path; the scenario in the top bar; a crew timing tower with shared target attention (vessel or terrain) over the last 30 seconds; a 60-second telemetry trace; and an analyst panel for each crew member.
- **Debrief:** at the bottom of the Sortie page. A cockpit-style summary of the whole crew window (dials, sector times, head-to-head bars, a full trace) and training notes that link the numbers to published research.
  - **Download cockpit (PNG):** the summary image, 1920 x 1080.
  - **Download debrief pack (HTML):** the image plus training notes, caveats and references in one file. Open it in any browser and print to PDF if needed.

Keys on the Sortie page: Space play or pause, Left and Right arrows 5 s, comma and full stop frame step, R replay with start lights.

## Adding recordings

### In the browser (any copy, including GitHub Pages)

1. In Pupil Cloud, download each recording as **Timeseries Data + Scene Video** and unzip it.
2. Open the viewer, choose **Sortie**, and drop the pilot's folder on the Pilot card and the aircrewman's folder on the Aircrewman card (or click a card and choose the folder). A folder holding both, such as one containing `Pilot_Sortie_1` and `Aircrew_Sortie_1`, can be dropped on either card.
3. Press **Analyse and open sortie**. The page scans each scene video at 8x speed to label the areas, so a 20-minute recording takes about 3 minutes. Keep the tab open and in front while it runs.

The files are opened by the browser on that computer and are never uploaded, so the viewer shows nothing to anyone who does not have the recordings. To save time on the next load, the browser keeps the area labels only (no video, gaze points or names); **Forget saved analysis** on the Load page clears them. If a folder contains the `_sortie_cache.json` written by `tools/build_sortie.py`, those labels are reused and no scan is needed.

**Audio notes.** Audio files in a crew member's folder (for example `Pilot_Sortie_1/RNAS Culdrose 3.m4a`) are attached to that person, both when the folder is loaded in the browser and when `tools/build_sortie.py` builds the data. More can be added with **+ Add audio file** on a Load card, or **+ Add audio** (or dropping a file on the Audio track) on the Sortie page. Set where each starts in that person's video (minutes:seconds) on the Load card, or drag the clip along the **Audio** track (arrow keys nudge 1 s, Shift+arrow 0.1 s; click a clip to play from its start). Notes play in step with the videos and follow the speed setting; **Analysis audio On/Off** switches them. Notes play through Web Audio: each is decoded into memory once (the Audio readout says "preparing audio" until then, and an ordinary audio player stands in meanwhile), and sound is switched on by the first click or key press on the page. If the browser still holds sound back, the page says so. Placements are remembered on that browser. `RNAS Culdrose 3` starts at 12:19 by default.

Browser labels agree with the Python builder's about 9 times in 10 (sectors match closely); small differences come from frame timing and scaling. Use Chrome, Edge or Safari.

### With the Python builder (this computer)

1. Put each Neon **Timeseries Data + Scene Video** export in a folder named `<Role>_Sortie_<n>` next to `index.html`, for example `Pilot_Sortie_1`, `Aircrew_Sortie_1`, `P1_Sortie_2`, `P2_Sortie_2`, `Observer_Sortie_2`. Keep the export's own layout (the dated recording folder with `gaze.csv`, the scene `*.mp4`, `fixations.csv`, `blinks.csv`, `imu.csv`, `world_timestamps.csv`, `info.json`).
2. Run `python3 tools/build_sortie.py`. It rebuilds `assets/sortie_data.js` and prints the scenario it found for each sortie. The video analysis takes about a minute per 20-minute recording and is cached. `--only Pilot_Sortie_2` analyses one folder now (others use their cache); `--fresh` redoes the analysis.
3. Refresh the page.

The builder needs Python 3.8 or later. Area labels need `opencv-python` and `numpy` (`pip install -r requirements.txt`); without them everything else still builds.

## Badges

The squadron badges and the Royal Navy logo in `crests/` (`814.png`, `820.png`, `824.png`, `845.png`, `846.png`, `rn.png`) are the official images from Wikipedia, where they are marked Crown copyright and used under fair use. They are published with the site so every copy shows the real badges; a drawn stand-in appears only if a file fails to load. To use better artwork, replace those files with PNGs of the same names (transparent background, about 600 px tall).

## How it works

**Sync.** Each recording's start time comes from its `info.json` (the Neon companion phone's clock). The sortie clock starts at the earliest recording, and each video plays at sortie time minus its own offset. While playing, the first running video drives the clock and the other follows with small speed corrections, or a jump if it drifts by more than 0.35 s. The crew window is the stretch when both sets of glasses were recording.

**Scenarios.** The viewer handles more than one kind of serial. Each sortie is worked out from its scene videos, from both crew members' views:

| Scenario | Found when | Target area (code 1) | Sectors |
|---|---|---|---|
| Vessel transfer | the red-hulled vessel is in view for at least 12% of the recordings | Vessel | V1, V2... vessel in view |
| Cliff and island insertion | rock and cliff fill at least 5% of the frame for at least 25% of the recordings | Terrain | T1, T2... land fills an eighth of the view for 15 s or more |
| Open water | neither | none (outside or inside only) | none |

Every label, explanation, dial, sector table and training note follows the scenario, and the terrain notes use their own research (hover cues, hoist operators' scanning, cliff winching incident reviews). Both detectors run in the one video pass, so changing the scenario never needs a new analysis. To set a scenario or title by hand, add `sorties.json` next to `index.html`, for example `{"2": {"scenario": "terrain", "title": "Cliff and island insertion"}}`. Nothing needs processing in Pupil Cloud beyond downloading the export: drop the folder in, and the scenario, areas, sectors and debrief are all worked out here. (If a recording happens to carry events, they show as white markers on the timeline; they are never needed.)

**Areas.** There are no hand-drawn areas. Every 0.1 s, and for every fixation, the patch of scene video under the gaze point is labelled: in a vessel transfer, mostly saturated red is the **vessel**; in a terrain insertion, rough, rock-coloured patches (cliff, island, landing site, or grey granite beside rock) are **terrain**; smooth sea, sky or white water is **outside**; everything else is the **cockpit** or **cabin**. Vessel labels agreed with a by-eye check of 54 clear-cut fixations about 9 times in 10. Terrain labels agreed with a check of 148 fixations from Sortie 2 99% of the time for the pilot and 86% for the aircrewman; those thresholds were set on that same sample, so expect a little less on new footage. Gloves, faces, kit, the hook and the winchman are the usual confusions in the aircrewman's view. Run `python3 tools/build_sortie.py --debug` to write check images for both scenarios to `assets/_build`.

**Sectors.** Vessel-in-view sectors (V1, V2...) are stretches where the vessel fills a visible part of the frame for at least 4 s; close-to-terrain sectors (T1, T2...) are stretches where land fills at least an eighth of the view for 15 s or more. Both are merged across the crew. Sector colours on the debrief use Formula 1 conventions to rank sectors against each other (purple highest, green at or above the median, yellow below); they are not a standard.

**Training notes.** The notes are generated from the sortie's numbers with simple rules, then linked to published research. They come from one sortie and automatic labels, and most of the research is fixed-wing or simulator work with small samples. Treat them as prompts for discussion with the crew and instructors, not as an assessment.

## GitHub Pages

The repository contains viewer source and documentation only. The `.gitignore`
keeps all other images, Neon exports, scene videos, `assets/sortie_data.js` (derived
gaze data), phone photos, documents and generated build files on this computer.
The Pages workflow adds an empty data stub to the published copy, which uses
CSS-only backgrounds. On that copy a sortie is viewed by loading the recordings
on the Load sortie page; they are read in the visitor's browser and never sent
anywhere. Do not add gaze data, recordings, voices, faces or identifying media
to the public repository.

Pushing to `main` runs `.github/workflows/pages.yml` and publishes the static
site with GitHub Pages. Keep the recordings and any generated data local.

Before sharing this project publicly, confirm that the text and code can be
shared with the squadron and under the relevant ethics approval. Add a licence
file if you want others to reuse the code.

## Files

| File | Purpose |
| --- | --- |
| `index.html` | The app (single file, no build step) |
| `Open_Sortie_Viewer.command` | Double-click launcher for macOS |
| `tools/serve.py` | Local server with video seeking (HTTP Range) |
| `tools/build_sortie.py` | Builds `assets/sortie_data.js` from the recording folders |
| `requirements.txt` | Optional Python packages for the area labels |
| `assets/` | Local-only images, generated gaze data and build outputs |
| `.github/workflows/pages.yml` | Publishes the source-only site to GitHub Pages |
