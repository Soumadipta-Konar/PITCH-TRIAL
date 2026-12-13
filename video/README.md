# PitchTrial Launch Video

Cinematic 50-second `1920x1080` (`30 fps`, H.264 + AAC) launch video rendered with **HyperFrames**.

- **Composition source:** `video/composition/`
- **Rendered MP4:** `video/pitchtrial-launch.mp4`
- **Poster / Frame 0 thumbnail:** `video/pitchtrial-poster.jpg`
- **Share caption:** `video/share-copy.txt`

## Prerequisites

- Node.js `22+`
- `ffmpeg` and `ffprobe` on `PATH`

## Validate, Preview, and Re-Render

Run these commands from `video/composition/`:

```bash
# 1. Lint & browser audit (layout, WCAG contrast, audio, motion craft)
npx hyperframes lint
npx hyperframes check --json

# 2. Interactive Studio preview in browser
npx hyperframes preview

# 3. Render 1920x1080 @ 30fps MP4
npx hyperframes render --quality delivery --output ../pitchtrial-launch.mp4
```

*(If running via the workspace-local HyperFrames skill CLI without global install, replace `npx hyperframes` with `node ../../.agents/skills/hyperframes/scripts/plugin-cli.mjs`.)*

## Re-Extract & Bake Poster Thumbnail (Frame 0)

```bash
ffmpeg -ss 45.5 -i ../pitchtrial-launch.mp4 -frames:v 1 -q:v 2 ../pitchtrial-poster.jpg
ffmpeg -y -i ../pitchtrial-launch.mp4 -i ../pitchtrial-poster.jpg \
  -filter_complex "[0:v][1:v]overlay=0:0:enable='eq(n,0)'[v]" \
  -map "[v]" -map "0:a?" -c:v libx264 -crf 18 -preset slow -pix_fmt yuv420p \
  -c:a copy -movflags +faststart ../pitchtrial-launch.poster.mp4
```

## Customizing Text, Colors, and Audio

- **Brand palette & fonts:** Declared in `data-composition-variables` inside [composition/index.html](composition/index.html).
- **Scene text & timings:** Edit the HTML files inside `video/composition/compositions/` (`scene-hook.html`, `scene-problem.html`, `scene-panel.html`, `scene-arena.html`, `scene-stakes.html`, `scene-cta.html`).
- **Music & SFX:** Swap files inside `video/composition/assets/music/` or `assets/sfx/` and update `<audio id="bg-music">` or SFX `<audio>` tags in [composition/index.html](composition/index.html).
- **Music credit:** Sascha Ende, `ende.app` ("Happy Beats / Business Moves Vol. 12", CC BY 4.0). SFX: Kenney.nl & Keyboard Soundpack #1 (CC0).
