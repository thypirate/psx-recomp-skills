# HD replacements for pictures, menus and movies

Lessons from one port where the user wanted upscaled title, gallery, menu and movie pictures. Everything made this way
comes from the disc: keep it in a private local kit, out of git, releases and uploads (legal.md), and do not send disc
pictures to an online upscaler. The code that loads such packs can be shared; the pictures cannot. Ask first whether the
user wants AI pictures at all: without them, the movie filters in image-quality.md are the option every player can get.

Framework docs: `docs/HD_TEXTURE_PACKS.md`, `docs/FMV_HD_TIMELINE.md`. Full-screen still replacement exists only in the
fork `thypirate/psxrecomp` (main).

## Which path shows which picture

| Picture | Path | How to replace it |
| --- | --- | --- |
| Title, loading covers, gallery pages | Copied straight into VRAM as a direct-colour image | Match the exact uploaded pixels, draw the HD picture instead. The texture pack loader never sees them |
| Menu background, icons, fonts | Textured polygons and rectangles | HD texture pack |
| Movies | 24-bit frames from the MDEC | HD movie pack, one picture per frame |

- Find the path before upscaling anything: run one picture of each kind through the game first.
- An always-on texture pack cost a quarter of the frame rate inside a level. Switch it off in gameplay if only menus use it.
- Full-screen pictures at 4K need about 25 MB each. Keep the few that must appear at once, load the others on demand, and
  load the neighbours of the page on screen.
- Match movie frames by disc sector. Matching by picture similarity took wrong frames in dark scenes as soon as more than
  one movie was in the pack.
- Play every replaced movie from start to end in a hidden run and count lookups, hits and misses.
- A new source file that the renderer calls also has to reach every standalone renderer test, as a stub or a source.
  A game that builds does not prove it: run the framework's runtime tests before opening the pull request.

## Extracting

- Decode movies losslessly and keep the frame numbers. PS1 movies are progressive: no deinterlacing, no added frames.
- State the colour conversion explicitly and use the same one everywhere. A default conversion gave visibly different
  numbers (about 38 dB) from the exact one; compare one frame from each tool before a long run.
- 512x240 stills are shown at 4:3. Stretch them first, then upscale, or circles come out as ovals.

## Still pictures

- Score every small area (8x8 disc pixels) against the original, not the average: averages above 99% hid areas at 22%.
  Agree on a minimum with the user. Correct only the areas below it; correcting everything blurs the gain away.
- The score does not see invented detail. Models turned tiny lettering into sharp nonsense that still passed. Look at
  letters, faces, logos and signatures by eye, and put the disc's own pixels back for small text.
- Menu letters: users noticed at once when they were too clean. Disc-size letter pixels over an HD background looked right.
- A scan of the same printed artwork gives true detail where a model can only guess. Sites that refuse automated
  downloads stay refused: ask the user to save the pictures.
- Another platform's version is not automatically sharper. Compare one picture before planning around it.

## Movies: why they shimmer

An image model sees one frame at a time, so it draws the same detail differently in each. Compression noise in the source
changes per frame and is sharpened too. Small moving faces suffer most: a face about 12 pixels wide became another mask
in every frame, while large shapes looked fine.

What was tried on the same 30-second movie:

| Way | Result |
| --- | --- |
| Image model alone | Sharp, shimmers |
| Averaging neighbours where the disc picture stands still | Halves the flicker of still areas, does nothing for moving faces |
| Video model (groups of 21 frames) | One steady face, but smears in very fast motion, a small jump where groups meet, and about 7 s per frame |
| Image model on a motion-averaged, double-size input, used only where the sharp result keeps changing, then motion-following averaging | Steadiest and chosen by the user; faces are softer and closer to the disc |

How the last one works:

1. Estimate motion between neighbouring **disc** frames (dense optical flow), never between upscaled ones.
2. Average each disc frame with its neighbours along that motion, only where the warped neighbour agrees. Keep the
   result at double size and upscale it: this is the soft version.
3. Find where the normal sharp version still changes after following the motion. Blend in the soft version there (a few
   percent of the picture).
4. Average the mix with two neighbours on both sides along the motion.

- Decide "stands still" and "agrees" on all colour channels and keep a margin around moving parts. A grey-only test let
  other objects through as coloured blotches.
- Check for ghost trails in the frames that changed most, not in frames picked by hand.

## Judging a movie

- Test a whole movie. A 45-frame sample said the video model was steadier; the full movie said the opposite.
- Measure still areas, moving parts (after following the motion) and small faces separately. The still-area number improved
  by half while the user still saw a face shimmer a lot.
- Put five neighbouring frames of the smallest face side by side. That showed in seconds what the numbers had missed.
- A measurement that uses the same motion estimate as the filter favours that filter. Let the user judge the motion in
  a side-by-side video with sound, and offer the original too.

## Long runs on the graphics card

- Time a short run, then tell the user the total before starting: the candidates ranged from half an hour to a day and a half.
- Work in small steps, write to a temporary name and rename when complete, skip what exists, keep the PC awake. Kill the
  run in the middle once and check that it continues.
- Let the processor prepare one movie while the graphics card upscales another.
- AMD cards older than a tool's stock build can still work with AMD's own PyTorch build for that chip. When its convolution
  library fails, switch it off, or replace 3D convolutions by sums of 2D ones and check the result against the original.
- Record each model's licence with its files. Some popular upscaling models are non-commercial and need credit.
