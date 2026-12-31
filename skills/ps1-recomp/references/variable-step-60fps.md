# 60 fps by letting the game step on every vblank

A third way to 60 fps, for a game whose logic already works with **elapsed time**: each pass measures the time since
the last one and moves things by that much. Let the loop run after one vblank instead of two. Logic, input and camera
then really run at 60, with no in-between pictures and no delay. The price: the original never made a step of one
vblank, so nobody tested it, and every place that quietly counts passes goes wrong.

| Method | Logic runs | Choose it when |
|---|---|---|
| [smooth-motion-replay.md](smooth-motion-replay.md) | as in the original | first choice; drawing changes little state |
| [smooth-motion-60fps.md](smooth-motion-60fps.md) | as in the original | drawing cannot be repeated |
| this file | twice as often | logic uses elapsed time, drawing and logic cannot be split, or 60 Hz input matters |

Test the outcome before you choose. On one racer shorter steps gave more crashes (4 of 8 test rides against none),
though the race used elapsed time everywhere. It went back to the original step with halfway pictures. On an action
game this method worked, after repairs in about 20 places.

## Is a value based on time or on passes?

- **One run, clock pushed.** Step frame by frame and push the game's clock ahead by K before chosen passes. A
  time-based value jumps by its speed times K. A per-pass value does not move more. A jump that stops growing shows a
  cap.
- **Find all clock readers.** Scan for gp-relative loads **and** for absolute `lui` + `lw` pairs. On one game the
  first form found 1 reader and the second 90.
- **Look at a step of one.** A routine can take a full step for any time below three. It is right at the original's
  steps and twice too fast at one.
- Read 16.16 values as whole words. Halves look like noise.

## Things that count passes

Each of these was a bug on a real port.

| Pattern | Sign | Repair |
|---|---|---|
| Full step for any small time | moves or animates twice too fast | half a step; for integers `v >> 1`, then `v - (v >> 1)` |
| Acceleration, friction, a cap, once per pass | wrong jump height or top speed | on every second pass, except for a value the game set anew |
| "`+= constant`, clamp" on an input or stick ramp, read by a time-based formula | aim speeds up too fast | half the constant |
| Global pass counter for blinks and phases | blinks twice as fast | hold the counter on every second pass, not its readers |
| Counter with a mask: `(n + id) & 31 == 0` | an event never happens in code that runs on every second pass | the counter must go at the same rate as that code |
| Timer that acts "while set" | a lock ends one vblank early | at a step of 2 it covers 2 x ceil(T / 2): round odd values up when they are set |
| Camera moves a fixed share `f` of the way | camera too tight | share `1 - sqrt(1 - f)`; half the share lags |
| Random roll per call, attack delay per call | enemies attack more often | run that handler on every second pass |
| Effect lists | effects end early, or blink when held | hold the update only; check if another walker draws |

- **The same movement can exist twice** (ground and wall, or walking and swimming). Look for every routine with the
  same calls, and test every state the player can be in.
- "The game set this value anew" is a comparison with the value left by the last pass. Allow for the game's own
  rounding between passes.
- A counter that runs too fast matters only when something reads it. List its readers before you write a repair.

## Objects with their own code

When each kind of enemy has a handler full of per-call counts, do not repair each one. Split it: in the first pass
only animation and movement, in the second pass the whole handler with the time of both, moving only the rest.

- **Flags that live for one pass** (skip a scene, a button press) must reach every handler in that pass.
- **Objects moved by other objects.** Find who writes the position (write trace) before you say that the handler moves
  it. Measure from the place where the object was last drawn.
- Keep the game's order of move, transform and attached parts.

## Compare the two rates

- **Count passes** in every run. Heavy scenes run below the original's best rate, so per-pass effects look "faster at
  60" when they are right.
- **One process per run.** A savestate load does not reset everything.
- **Same effective input.** A button held for N vblanks covers ceil(N / 2) passes at 30. Compare the result (aim
  angle, position) first. Test tap lengths of 2, 4, 6 and 8 vblanks before you read AI numbers.
- **Path drift is no fault.** Input is read twice as often, so a played route ends elsewhere. Switch the rate shortly
  before the event, on the same path.
- For AI, give several runs different random seeds, the same set at both rates.
- Compare speeds, jump heights, camera paths, attack rates and scene lengths, level by level, not pictures.

## Time for two passes

The guest must do in one vblank what it did in two: raise the CPU scale and shorten the modelled GPU time, only while
the level loop runs (smooth-motion-replay.md, "When to open the fast mode").
