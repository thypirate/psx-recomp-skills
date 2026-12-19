# Texture filtering, dithering, post shaders and movie filters

Framework docs: `docs/STABLE_TEXTURE_FILTERING.md`, `docs/POST_EFFECTS.md`, `docs/HD_TEXTURE_PACKS.md`,
`docs/FMV_HD_TIMELINE.md`, `docs/config_schema.md` ("Video block": the title baseline vs player settings).

## Settings precedence

The title's `game.toml` video section is the baseline; a player's saved settings override it (and an unsaved
player profile may have its own defaults). When a test or benchmark looks wrong, first print the effective video
state. Ship the defaults you tested, and remember that changing the title default does nothing for players who
already saved settings.

## Texture filtering

- Bilinear-style filters must sample only texels the PS1 actually draws. The PS1 never draws the last column/row
  of a polygon's texture range (right and bottom edges), and that texel often holds the neighbouring texture; a
  filter that blends it in draws thin coloured lines between tiled panels. Keep a maximum UV only on edges where the
  hardware samples it.
- Texture windows and CLUT changes mid-frame affect filters; check `E2` (texture window) when seams appear.
- No mipmaps on the PS1: far textures shimmer in every mode. That is original behaviour, not a filter bug.
- Any 60 fps in-between must use the same filter and the same "which primitives get filtered" rule as game frames.

- **A fade can be the screen drawn over itself.** One game fades its logos by drawing the screen as a 15-bit texture
  onto its own place, a little darker, every frame. Any filter mixes neighbours in on each pass, and an interpolated
  coordinate a rounding error below its integer does the same without a filter: the picture smears. Recognise a
  triangle that copies one texel per pixel with integers, and give it exactly that texel, in every renderer.
- A regression test for such a fault must fail on the old code. The first test here passed without the fix: its
  background was black, and the filter skips texel 0. A grey background showed the fault.

## Dithering and shaders

- At high internal resolution, use scaled (fine) dithering; native-scale dithering becomes a checkerboard.
- The GPU dithers texture-modulated polygons but not rectangle primitives; renderer shortcuts that draw quads as
  rectangles change dithering and can cause shimmer when another path draws the same thing as polygons.
- "Dithering off" is not "no rounding". The console rounds every shaded colour down to 5 bits per channel; dithered
  paths do that as part of the dither. One port's "Off (true colour)" mode returned the full-precision colour with no
  floor: about 4/255 brighter on average, dark areas 20-35% brighter than the console. Compare each dithering mode's
  brightness against the reference, not only its pattern. A semi-transparency blend built on a different colour
  basis (k/31 instead of k*8/255) also read about 2% brighter with the accurate-blending option off.
- Post shaders (sharpen, clarity, saturation): mask them to 3D so HUD and text stay untouched; keep sharpening light
  (strong sharpening made small faces and far textures sparkle on one port); make sure "0" really means off.
- Anti-aliasing and supersampling are player choices; measure cost.

- Live switches for A/B runs (debug server): `texture_filter` mode 0..3, `dithering` 0 off / 1 on / 2 fine,
  `post_shader` with a path (empty = off). Compare with `present_shot` from the same savestate and frame.

## Is the artifact ours?

A visual report on an enhanced build (squares in the sky, a flickering seam) is often in the game's own data. Before
changing anything, take the same savestate and frame and turn one setting off at a time: texture filtering,
dithering, geometry correction (PGXP), perspective-correct texturing, the post shader, then Classic. Add a Classic
picture at native resolution as the original reference. If the artifact survives in native Classic, it is the
original; record it (playtest-loop.md, fix log) and leave it unless the user wants an enhancement. Example: a sky
mesh whose quads map their texture at very different texel densities showed as a patchwork of squares at high
resolution, and just as clearly in native Classic; it was left as is.

A brightness difference is not always lighting. A large floor polygon near the camera read about 10% darker than the
reference; only perspective-correct texturing off restored it. The corrected texture coordinates showed another part
of a stained texture. Bisect the options before you call a region "darker lighting".

## Movies (MDEC)

PS1 movies (STR) are decoded by the MDEC into either:

- **24-bit** output, usually shown through a 24-bit display mode (cutscenes). The framework's movie filter can
  upscale these (bicubic, optional chroma smoothing).
- **15-bit** output, uploaded into the framebuffer like any image (often in vertical strips) and then drawn over
  (title backgrounds with menus on top). A 24-bit-only movie filter misses these; recognising uploads whose source
  is recent MDEC output and filtering them as they enter the high-resolution framebuffer fixed one title screen,
  while menu text drawn afterwards stayed sharp.

Check that the filter reaches the movie at all: not every game's frames take the path the filter recognises. On
one game the intro movie gave 0 on the filter counters (`fmv_upload_filter` uploads, `fmv_filter` 24-bit frames),
and filtered and nearest pictures matched to the pixel: leave the filter out and log the path as open.

Measure before choosing: a typical cutscene is 512x240 letterboxed and stretched by non-integer factors, so nearest
filtering makes uneven 2-3 pixel columns. On one port bicubic cut jaggies by about 70% with the same sharpness;
chroma smoothing that samples the nearest source pixel added steps with bicubic, so it stayed off.
Compare filter combinations on fixed movie frames (crop sheets) and let the user judge the look.

A dedicated movie enhancer beat bicubic on the same port (no AI upscaling, no new detail): in the presentation path,
pass 1 removes the 8x8 block grid and rebuilds chroma from 2x2 cells weighted by luma and chroma distance; pass 2
is a directional (edge-following) pass on a fixed 2x grid; then a linear sample to the output size. Cache the result
by comparing the scanout bytes, so a still frame is not filtered again. Measured against bicubic: block-edge step
0.53 vs 1.01, ringing 0.0006% vs 0.076% of pixels, cost 0.29 ms at 1440p. Keep an environment variable and a debug
command to force each filter for A/B.
