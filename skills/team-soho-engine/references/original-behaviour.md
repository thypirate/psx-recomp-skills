# The original game's own behaviour

Check a report against these before fixing it. Each was seen in the game's own frames with PGXP, the depth buffer,
precise culling and 60 fps all off (and, where it says so, at 4:3).

- **Intro's last shot:** the camera flies through the player's car into the cockpit; the driver's back shows as a
  black block and the number plate mirrored. Left as is.
- **Number plate over a wheel in the intro close-ups:** another car's mirrored plate draws over a wheel. At 4:3 it sits
  at the screen edge and barely shows; widescreen shows more of it. The close-up sorting fix (car-detail option)
  removes it; "original" keeps it.
- **Driver seen from behind:** in the chase views the seat headrests hide almost all of the driver except the top of
  the head. That is how the car is modelled. In the side close-ups the headrest covered the face because of the
  coarse sort; close-up sorting fixes that one.
- **Distant cars with black bars:** inner faces through the body when a full model is drawn far away. The game draws
  the low model there, so the original never shows it.
- **A fifth car in view is not drawn** (per-frame model slots run out). Fixed only with the full-car option and the
  8 MB RAM mode.
- **Gaps in the road beside the car** (bumper view, car at an angle), with old pixels and HUD traces in them: in the
  original too (renderer, "Near ground and tyre marks"). Fixed with a true clip test and one more split level.
- **A car beside the camera misses a panel** for about 3 frames: in the original too. Fixed by moving too-near corners to
  the near limit.
- **Sky in place of the ground around player 2's car** at the start: the splitter's pools are full. A smaller gap shows
  with every feature off; wide views make it worse.
- **A small red piece in the front wheel arch** at the USA start, and **a blue post behind the car** at the Stuttgart
  start: in the original. Left as they are.
- **Faint driver behind tinted glass** in the chase view: the same in the game frames.
- **The attract demo** uses TV-style cameras with a segment list and view start of their own: far-view hooks on the race
  path do not fire there. Hook that path too.
- **Race slowdown (inferred):** a frame that takes longer than 2 vblanks slows the race; it does not skip.
- **Not the original:** a "time up" or retry screen that alternates between two pictures above the horizon was the port's own
  widened sky. Its bottom edge rose above the game's line and left a band that nothing draws.
