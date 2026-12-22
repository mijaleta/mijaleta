# Contribution skyline

The animated image at the bottom of [my profile](https://github.com/mijaleta) is not a service —
it is rendered here, in Blender, from my live contribution calendar, twice a day.

![The rendered skyline](https://raw.githubusercontent.com/mijaleta/mijaleta/output/skyline.webp)

## How it runs

[`.github/workflows/skyline.yml`](../.github/workflows/skyline.yml) runs on a cron twice a day.
It installs Blender as a Python module (`bpy`), runs the three stages below, and force-pushes the
result to the orphan `output` branch — force-pushed so that branch never accumulates history,
which matters when each run adds about 1 MB of image.

```
fetch.py  ──>  data.json  ──>  render.py  ──>  frames/*.png + projections.json
                                                      │
                                                      v
                                               post.py  ──>  skyline.webp  (+ .png, -still.webp)
```

### 1. `fetch.py` — the data

Pulls the contribution calendar from GitHub's GraphQL API, then walks every year in
`contributionYears` to compute an **all-time** longest streak rather than a 12-month one.
If GraphQL is unavailable it falls back to scraping the public calendar page, so a token hiccup
degrades the numbers instead of breaking the daily image.

### 2. `render.py` — the 3D pass

Builds the scene procedurally in Blender and renders with Cycles at 1120×440, 48 frames, 24 samples.

Two decisions worth calling out:

- **Bar heights are logarithmic.** A single 400-contribution day against a median of ~5 would
  otherwise flatten the entire year into the floor.
- **Shading uses quartiles of my own active days,** not GitHub's `contributionLevel`. GitHub's
  levels are computed against a distribution that one outlier day squashes, so almost every bar
  lands in the lightest band. Quartiles of the actual non-zero counts keep the skyline readable.

It also writes `projections.json`: for each frame, the **screen-space** position of the peak bar,
today's bar and the month ticks, obtained with `world_to_camera_view`. That is what lets the next
stage draw labels in 2D that track objects moving in 3D, without the compositor needing to know
anything about the scene.

### 3. `post.py` — the 2D pass

Reads those projections and finishes each frame with OpenCV and Pillow: bloom restricted to
saturated highlights, a vignette, the detection-style brackets and tags over the peak and today's
bar, the stats HUD, and rounded corners. Frames are encoded as an animated WebP at 67 ms per frame.

It also emits a single still frame. The profile README serves that still to anyone whose system
asks to reduce motion, via `<picture media="(prefers-reduced-motion: reduce)">` — 0.08 MB instead
of 3.6 MB, and no movement for people who would rather not have any.

HUD text is sized for the image being displayed at roughly 600 px wide on the profile, not at its
native 1120 px, so the month and streak labels stay legible there.

## Running it locally

```bash
pip install -r skyline/requirements.txt
python skyline/fetch.py YOUR_GITHUB_LOGIN data.json      # set GH_TOKEN for the all-time streak
python skyline/render.py data.json frames --frames 48
python skyline/post.py data.json frames skyline.webp --still skyline.png
```

`render.py --only 0 --samples 8` renders a single cheap frame, which is the fast way to iterate on
the scene.

Measured on a `ubuntu-24.04` runner: installing `bpy` 47 s, fetching 3 s, the 48-frame Cycles
render 439 s, compositing 5 s — about nine minutes end to end, comfortably inside the job's
40-minute timeout.

## Tests

`fetch.py` decides which numbers the skyline shows, and its fallback parses undocumented markup,
so it carries a test suite — stdlib `unittest`, no network, no Blender:

```bash
python -m unittest discover -s skyline -v
```

The workflow runs it before installing Blender, so a mistake there costs seconds rather than the
seven-minute render. The drift cases are regressions: they fail against the version of `fetch.py`
that would silently read a changed calendar as a year of zeros.

## Fonts

[JetBrains Mono](fonts/OFL-JetBrainsMono.txt) and [Unbounded](fonts/OFL-Unbounded.txt),
both under the SIL Open Font License; the license files sit beside them in `fonts/`.
