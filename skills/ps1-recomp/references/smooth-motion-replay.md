# 60 fps by running the game's own loop twice

A second way to make in-between pictures. The method in [smooth-motion-60fps.md](smooth-motion-60fps.md) records the
game's triangles and moves them. This one lets the **game** draw the extra picture: set its state halfway, run its
main loop once more without a logic step, then put the state back. It needs no triangle tags, no pairing, no camera
fit and no second renderer, so it works with every renderer and draws exactly what the game draws. On one racer it
gave a full 60 fps in races and in 3D menus. Try it first where it fits.

## Does it fit?

Look for a logic step that counts **elapsed vblanks**: after each swap the loop stores how many vblanks passed and
runs its logic that many times (or that number divided by the designed wait). Then a pass with a count of zero draws
and does no logic, and that pass is your in-between.

- Find the main loop and its wait variable (investigation.md, "Engine research recipes"). Change the wait live while
  you count draws and logic steps. Draws go up and logic per second stays: it fits. Both go up together: the game has
  one fixed step per picture, and this method needs a place to skip the logic call itself.
- The drawing code must not own much state. Things it changes (animation counters, "visited" marks, message lists)
  have to be put back, see below.
- The guest must be able to draw twice in the old time. The method costs emulated CPU and GPU time, not host
  rendering tricks. Check the host's slack first (measuring-performance.md).

## The pass, step by step

1. Let the swap after a real pass go at the next vblank. Change the argument at the wait's entry, only for that
   caller, and not the game's own wait variable: the variable then stays original in savestates too.
2. At the top of the next loop pass keep a copy of RAM. Write the halfway state between what the last picture showed and
   what the state is now: camera, vehicles, objects, particles, and the logic clock where drawing reads it (bobbing,
   rippling, swaying). Set the vblank count to zero.
3. Let the loop draw and swap. Draw the HUD from the real state, not the blended one. Skip calls that reach hardware:
   music, sounds, pads, memory card, the loader. Clear new button presses and leave countdowns alone, so a press and
   an exit count once.
4. At the next loop top put the data back and hand the vblanks of both passes to the logic. Logic, timers and
   per-picture counters then run exactly as often as in the original.

Leave out cuts: when the camera or an object jumps, draw no in-between. Scenes that move the whole world back by a
fixed piece (an endless tunnel) need the older state moved by the same piece before blending.

## What to put back, and what never

This list is where the bugs are. Each line below was one.

- **A list and its counter together.** One list was left out while its count was put back; the next walk ran past the end
  and wiped RAM. The game froze only after a race ended.
- **Marks the drawing code leaves** (a "visited" stamp per grid cell): put them back, or the next real pass skips those
  cells. Check the range on the largest level, not on the first one.
- **Never words that interrupt handlers write:** pad buffers, CD callback results ("track ended"), library vblank counts.
- **Never the draw buffers.** Leave them out by reading the game's own buffer pointer, not by an address range you
  inferred. A buffer that reached into a restored range had its packets overwritten while the GPU walked the list. It
  happened only with the widest view and a nearly full buffer.
- **Never the area a CD read is filling.** In a scene that streams the next level behind the picture, skip the loader in
  the in-between and leave its target area out of the put-back and of the blend.
- **Audit it.** After the in-between pass, list every word that still differs from the copy, over many scenes, and
  explain each one.

## The draw buffer number is also a clock

Games ask for the number of the draw buffer (0 or 1) to do something on every second picture: moving textures, wheel
spin, sound fades, the choice of the next music track. With one in-between per real pass, the game's own passes
always get the same buffer, so these effects stop, or run on every picture. Find **every** reader of that word and give the
ones that are not about drawing a counter of the game's own passes. Pictures did not show this; the hash comparison
below did.

## Time

Two pictures in the time of one need more than the console had.

- Raise the CPU scale only while in-betweens run. If a higher scale gives no more pictures, the limit is the
  **modelled GPU draw time**: on one port CPU x2 alone gave 0.71 passes per vblank, CPU x16 about 1.0, and CPU x2 with a
  quarter of the GPU time gave 1.0. The fork thypirate/psxrecomp has `psx_mod_set_gpu_time_scale` for it.
- The library's VSync gives up after a fixed number of loop passes. A faster CPU reaches that number before the vblank
  comes, and the wait returns early. Return to the normal scale for the wait.
- The original may itself miss its rate in heavy scenes. With the extra time those slowdowns go away, so a race can
  differ from the original there: random numbers drawn per picture are drawn more often. Remove the slowdown in both
  runs before you compare.

### When to open the fast mode

The CPU scale and the GPU time scale are a gate that you open and close. A gate left open caused faults on every port
that used it.

- **Open it only around the work of the extra picture.** Close it for every wait: GPU, disc, pad, swap. A wait in a
  loop then costs the host the whole scale. On one port a wait for packet memory inside the renderer cost 8 times its
  work and held one level at 26 pictures a second.
- **Close it when no picture came for some vblanks** (2 to 8). The game is loading or left the loop. Loads crawled,
  sound broke, or a movie scene ran at half speed while the gate stayed open.
- **Close it on every vblank outside the mode it is for.** A race can end without one more turn of its loop. A results
  page was skipped that way.
- **Waits that count loop rounds end early:** the library's VSync (above), the disc library, and the pad read of
  OpenBIOS. With that BIOS the game took the pad for pulled and opened its pause menu.
- **Savestates.** The CPU gate is part of a savestate, the GPU scale is not. After every load set both again. A state
  made with 60 fps on and loaded with it off ran the game too fast.

## Nested calls instead of a second pass

When draw, clean-up and flip are separate routines, one hook is enough: at the entry of draw, set the halfway state,
call draw and flip as guest calls (`psx_mod_call_guest`), put everything back, and let the original draw go on. Pads
and logic never see the extra picture. The rules above still hold, and these came on top:

- **Things drawn outside draw.** Texts linked by the logic step before draw, or by a routine after it, are missing in
  one of the two pictures and flicker. Copy those packets, or call that routine again.
- **Per-player code inside draw** (inventory, quick keys) now runs twice, and what it changes in the extra picture is
  put back. Your own hooks there must act only in the real one.
- **The first update after a load or a level start** has no older state: draw no in-between.
- **Take the bounds of level data from the game's own pointer.** A fixed start address was right for most levels and
  wiped the world of one.
- Debug writes to a restored range get lost. Write them between two passes.

If the loop draws first and steps after, the halfway state must stay in RAM until the next turn has drawn it. Put the
real values back before any game code reads them, and check what the game derives from them **while it prepares the
picture**: one racer makes the collision box of a person from the drawn pose, so a smoother pose changed the race.

## Proof

Use all of these; each found bugs that the others did not.

- **Blend 0 equals the last picture, blend 1 equals the next one.** Force the blend factor and compare pictures on every
  level. Explain what is left (smoke age, texture scroll, HUD digits).
- **Logic traces** with the option on and off: position and angle of every car per logic step, over several modes and
  player counts. They must be identical.
- **Hash all restored data per game pass,** on against off, with buttons scripted by game pass and not by frame. This found
  the buffer-number effects and a list of sprites given back twice.
- **Compare runs with steering,** recorded, from several savestates. Straight runs were equal while a steered one
  split off after some seconds.
- **Stress what is not driving:** pause, race end, result page, leaving, again and again (30 rounds), and random buttons
  in the menus. A race-only test passed while the race end froze the game.
- **Every level with every option at its heaviest together** (widest view, full models, longest view). Each option alone
  was fine when the combination stopped the game.

Pages where nothing moves (pause, results, options) can stay at the game's rate. Their code often reaches the memory card
and the drive, and there is nothing to gain.
