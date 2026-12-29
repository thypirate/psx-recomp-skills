# In-game menu, save states screen and launcher in the game's style

The framework can draw a stock in-game menu, a save states screen and a setup launcher. A port can give all three the
look of its own game. These lessons come from six ports that did it. Names of framework options change: read the
menu headers of the framework version you pin.

## Agree on the picture first

- **Show drawings before code.** Make a clickable mock-up of every page (HTML is enough) and let the user correct it.
  Taste is found in steps: on one project a coarser pixel size was asked for, tried and rejected ("too much"). Keep each
  approved version, so going back is a copy, not a redraw.
- **The approved drawing is the specification.** Same pages, rows, order, texts and colours. A first step that showed the
  full stock menu, correct but unstyled, was read as "nothing like the design". Do not hand over a step that looks
  different from the drawing without saying so before the user opens it.
- **Do not invent.** A screen without a drawing (save states, launcher, build progress) is made only from elements of the
  approved ones, or gets its own drawing first. List every difference you kept, with the reason.
- **Ask for all the screens at once.** The menu, the save states screen and the launcher with its first-start build
  wizard belong together: a player sees all three on the first day.
- Original art only: no logo, cover or box art, not even a cropped letter (packaging-release.md).

## Build it once, share it

- Put the drawing kit (canvas, fonts, one "look" per game) in code the ports share, and keep in each port only its own
  rows (the Game page) and the registration. Five more ports then cost one look each.
- A look names its rows by key, and the framework keeps the behaviour: value lists, saving, restart rules, input.
- **Compare with the drawing by numbers.** Draw every page to a picture outside the game (a small preview program on
  the same canvas code), and measure it against a capture of the mock-up: mean difference, brightness, text position.
  Browser fonts sit on another baseline and weigh more than the same font in a rasterizer. Two or three rounds with
  numbers replace many by eye.
- The launcher keeps its layout and sharp text. Coarse pixels suit the frame and the background, not small text.

## Settings rows

- **A row must show the value in effect for every legal setting**, not only for the ones it can write itself. A
  resolution row listed `1x` to `8x`; the settings file also allowed `1080p`, `1440p`, `4k`, `display` and `auto`, and the
  row showed `1x` for all of them. Right, then Left then really set 1x. It passed every test, because the tests used
  only values from the list. For each row, test every form the config parser accepts and the port's own default.
- When the current value lies between two steps, show the nearest one and let Left and Right go to the real neighbours.
- A row whose change restarts the game says so before the menu closes, and warns that unsaved progress is lost. A
  value put back to the running one needs no restart.
- A row that a build does not support says why or is left out. Rows can read "Unavailable" only because the port lacks a
  settings package the framework expects: check that before you call it a framework limit.

## Test

- Every page, every row in both directions, open and close by key, pad and mouse, save and load a state, and the same
  inside a level: the menu must cover the game and the game must go on afterwards. Run it on the kit's own build too.
- Window shapes: 4:3, 16:9, 21:9, a small window, and borderless fullscreen at the user's resolution. Mouse clicks must
  land after a size change.
- Other renderers: with the software renderer the framework may open a smaller menu of its own. In the version used, the
  debug server did not answer while that one was open. That is no hang: send real key messages to the window.
- Some input paths only exist for real devices. In release builds the debug server's virtual pad worked only headless,
  so a pad on the save states screen stayed untested. Put it at the top of the user's test list.
- A picture of each finished screen, taken from the real game, tells the user more than a list of passed checks.
