# The game's own behaviour

Check this list, then Beetle, before you call something a port bug.

- **30 passes a second at best**, lower in heavy scenes. Beetle measures the same.
- **The attract demo shows characters and HUD on black**, without the level. Beetle shows the same.
- **An enemy that never wakes.** Read its record first. It can be a prop, or wait for a script or a signal. One boss only wakes when
  the hero's look ray meets it.
- **Control comes back before a scene ends**, up to 20 vblanks, in some level openings.
- **The hero stands still for a moment after a scene or an event:** the input lock runs in game time.
- **Characters snap from one animation to the next** in one pass. The game has no transition.
- **Sets end.** A wide view shows the ends that 4:3 or the black bars hide. There is no data to draw there.
- **Movies of the publishers and the title are 4:3**, the game's own movies are letterboxed.
- **Pickups blink before they go away**, timed by a pass counter.
