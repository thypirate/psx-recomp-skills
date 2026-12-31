# 60 fps in an elapsed-time engine

Read ps1-recomp `references/variable-step-60fps.md` first for the method and the tests. This file lists what this engine needs.

The step the original makes is 2 or more vblanks. A pass of **one** vblank never happened on the console, so its handling
was never tested by the developers. The port lets the loop swap after 1 vblank and repairs each place that goes wrong.

## Pacing

- Skip the second wait: at `vblank_wait`, return at once for the call from `level_wait_second` only. Menus, fades and movies
  use the same routine and must keep it.
- The guest needs more than its own speed for two passes per 33 ms. Run a higher CPU scale and half the modelled GPU time,
  **only while the level loop runs**. With the gate open in a movie or a load, a busy wait that counts loop rounds ends
  early and the scene ran at half speed. Close the gate when 8 vblanks pass without a level pass.

## What goes wrong at a step of 1

"Half" means: the pass moves half of what a pass of 2 moves. Where the value is an integer, use v >> 1 on one pass and
v - (v >> 1) on the next.

| Part | Site | Original rule | Fix |
|---|---|---|---|
| Animation | `animation_step_add` | full step for any time under 3 | half at time 1 |
| Hero on the ground | `hero_step_ready`, `hero_velocity_saved`, `hero_fall_step`, `hero_movement_exit` | full step under 3; acceleration, friction and cut once per pass; the step becomes the new velocity | half step; acceleration, friction and cut (`vector_*`, by return address) on every second pass, except on an axis the game set anew; put the velocity back after the step |
| Hero on a wall | `wall_step_ready` | a second routine with the same rules | the same, again |
| Jump height | `jump_last_rise` | last partial pass scales by the time left | double the time left, at most 1 |
| Wall feeler | `hero_wall_feeler` | turns by a random step per pass | every second pass |
| Aim with the stick | `aim_ramp` | speed grows per pass | half the growth |
| Input lock | `input_lock_set` | a lock of T vblanks holds 2 x ceil(T / 2) | round an odd lock up to even |
| Attack lunges | `slide_dt` | the same controller runs after the handler | give the handler's pass only the rest of the way |
| Camera | `camera_slerp` (camera's call), `camera_target_ease`, `camera_distance_half`, `camera_distance_eighth` | a fixed share f of the way per pass | share 1 - sqrt(1 - f) |
| Camera shake | `camera_shake_decay` | amplitude shrinks per pass | hold on every second pass |
| Pickups | `pickup_lifetime`, `pickup_fade`, `pickup_motion` | count passes | hold life and fade every second pass; replace the motion by a time-scaled one |
| Effect lists | `effect_list_update`, `strip_effect_step` | update per pass, draw separately | update every second pass, draw always |
| Pass counters | `pass_counters_add` | +1 per pass | +1 every second pass |

How to tell "set anew": compare with the velocity left at the exit of the last pass, and allow for the game's own rounding. A fall is
rounded to a multiple of 64 between passes. Without that allowance gravity ran on every pass.

Hold the **pass counters** instead of fixing their readers. Module code uses `(counter + id) & mask == 0`; a handler that runs
only on every second pass and a counter that goes up on every pass can miss each other for ever.

## Enemies and other module objects

Their handlers count calls everywhere (attack delays, random numbers, scripts), and they are in modules. Do not fix them one by
one. Split the update in `object_update`:

1. First pass: tick and animation, then only `module_movement` without acceleration, friction and cut, then
   `render_transform`.
2. Second pass: the whole handler with an elapsed time of 2, but its movement moves only the second half.

Extra rules, each from a bug:

- The two EXE script handlers (`script_object_a`, `script_object_b`) need the same split.
- **Skip request.** A press that skips a scene sets a flag for one pass. Script objects must see it in that pass, so do not
  hold any object while the flag is set.
- Many modules move their objects in their own code, so those move only in the second pass. Draw them at the midpoint of the old
  and new place after the handler, and at the new place in the next pass. Leave the position itself alone.
- Some objects are moved by **another** object's handler, earlier in the pass. Compare with the place after their own last
  handler, not with the place at the start of this one.
- Keep the game's own order (move, transform, controllers), or the new place is drawn only every second vblank.

## Poses

The model decides how a pose is made (`pose_source`):

- **Angles and offsets** (the hero): cached per whole animation frame. Mix the stored values of this and the next frame, let
  the game build, then put the stored values back. Clear the cache number only when the fraction changes; building every
  pass is the largest cost of the feature.
- **Key poses with a weight**: add the fraction to the weight at `pose_key_weight`. The fill is per call already.
- **Stored matrices**: mix two of them in a buffer of your own (`pose_stored`, `pose_exit`).

## Results on the USA disc

Level by level, speeds, jump heights, camera paths, enemy attack rates and scene lengths match the 30 fps mode. Routes played
with the same buttons drift apart because input is read twice as often; that is not a fault.
