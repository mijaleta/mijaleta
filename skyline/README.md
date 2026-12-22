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

### When it fails

Both guards below fail the run rather than publish something wrong, which leaves the previous
image in place — stale beats incorrect. Because a scheduled run then fails unattended, the
workflow opens an issue labelled `skyline` pointing at the run, and files no further one while
that issue stays open. A failed *push* run opens nothing: you are already looking.

### 1. `fetch.py` — the data

Pulls the contribution calendar from GitHub's GraphQL API, then walks every year in
`contributionYears` to compute an **all-time** longest streak rather than a 12-month one.
If GraphQL is unavailable it falls back to scraping the public calendar page, so a token hiccup
degrades the numbers instead of breaking the daily image.

### 2. `render.py` — the 3D pass

Builds the scene procedurally in Blender and renders with Cycles at 1120×440, 48 frames, 24 samples.
The layout arithmetic lives in `geometry.py`, which imports no Blender, so where a bar sits and how
tall and bright it is can be tested directly — the part that can be wrong while the picture still
looks perfectly plausible.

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

Before writing anything it runs `check()`: the skyline half of the first frame must have some
light in it, and the frames must differ from one another. `fetch.py` guards the numbers; this
guards the picture. A real render has that half 0.37 lit and moves 13 levels over a quarter turn,
while a dead 3D pass leaves only the HUD and that half at 0.000 — so a broken material or camera
fails the run and leaves the previous image in place, rather than force-pushing black frames.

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
the scene. `--percent 50` halves the render too, but previews the 3D scene only: `post.py`'s HUD
is sized in pixels for the full 1120-wide canvas, so its text overlaps at smaller sizes. The
projections follow the scale correctly, so brackets and month ticks still land on their bars. The artifacts these commands leave behind — `data.json`, `frames/`, the images — are
gitignored, so a stray `git add -A` cannot commit a few megabytes of render output.

Measured on a `ubuntu-24.04` runner: installing `bpy` 47 s, fetching 3 s, the 48-frame Cycles
render 439 s, compositing 5 s — about nine minutes end to end, comfortably inside the job's
40-minute timeout.

## Tests

58 cases over the three things that can be wrong without anything crashing: the numbers the
skyline claims, where each bar sits, and where the labels land. Stdlib `unittest`, no network,
no Blender.

```bash
python -m unittest discover -s skyline -v
```

`test_fetch.py` and `test_geometry.py` are stdlib-only, so the workflow runs them **before** installing Blender — a mistake
there costs seconds instead of the seven-minute render. `test_post.py` needs OpenCV and Pillow and
runs straight after the install, still ahead of the render.

Both files are written to fail against the bug they describe, checked by reverting the fix and
re-running: the calendar-drift cases fail against the `fetch.py` that read a renamed tooltip as a
year of zeros, and removing the `bounds` clamp from `tag()` or inverting the vignette each break
two assertions.

## Fonts

[JetBrains Mono](fonts/OFL-JetBrainsMono.txt) and [Unbounded](fonts/OFL-Unbounded.txt),
both under the SIL Open Font License; the license files sit beside them in `fonts/`.
