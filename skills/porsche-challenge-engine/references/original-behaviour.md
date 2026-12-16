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
- **Faint driver behind tinted glass** in the chase view: the same in the game frames.
- **The attract demo** uses TV-style cameras through its own draw path: the far view does not apply there.
- **Race slowdown (inferred):** a frame that takes longer than 2 vblanks slows the race; it does not skip.
- **Open, not yet explained:** a "time up / game over" screen where the far hillside and the banner alternated with
  a frame without them (seen once by the playtester; not reproduced on two tracks).
