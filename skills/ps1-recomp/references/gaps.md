# Known gaps

Topics this skill has no tested lessons for yet. Treat everything below as starting points, label your own findings
as inferred until observed, and add what you learn back to the skill.

## Audio

Covered: when an XA voice line starts against Beetle (drive seek time, a game that counts sectors to end a line;
differential-testing.md, "CD timing differences worth knowing"), and music from CD audio tracks (cd-audio.md).
Also covered: a check of the XA sound path against the disc (differential-testing.md, "Check XA sound against the
disc").
Not covered: XA streaming and SPU timing at 60 fps presentation, under host turbo (fast loading) and with in-between frames. Unknowns: whether audio drifts when
the host runs faster than real time during loads, and how streaming audio interacts with a faster emulated drive.
Approach: measure with the framework's SPU event hooks and run reports; compare against Beetle with the same route;
never "fix" audio timing in the game layer.
Framework starting points: `docs/RUN_REPORT_CDROM.md`, the SPU event Beetle patch.

## STR / MDEC internals

Covered: filtering decoded movie frames (image-quality.md) and high-resolution replacement
(hd-pictures-and-movies.md). Not covered: decoding correctness, frame pacing of movies, audio/video sync.
Approach: compare decoded frames against Beetle at the same movie frame.

## Library identification

Not covered: identifying PsyQ/SDK library functions by signature (libgpu, libgte, libcd, libspu, libgs, libetc) to
name them automatically. What helps meanwhile: the SDK banner string and version, library strings ("CDROM: unknown
intr" and similar), the startup stub, BIOS call stubs (`A0`/`B0`/`C0` table calls). Framework starting point:
`docs/SYMBOLS.md`, `docs/FUNCTION_DISCOVERY.md` (naming loop).

## Two players

Partly covered: widescreen for a vertical split (widescreen.md, "Split screen and native-wide targets") and
in-betweens that keep both halves (smooth-motion-60fps.md, "Split screen has one draw area per half"), from one
port. A top/bottom split on another port works in widescreen and at 60 fps, with the line between the views fixed
(widescreen.md, "Top/bottom split line"). Up to four players on a multitap, with one shared camera:
input-latency-loading.md, "Multitap". Not covered: other split layouts, second pad mapping, netplay
(`docs/NETPLAY.md`). Set the player count in the config if the game has a two-player mode.

## Replay determinism

Not covered: player replays that stay in sync across builds. Native replays desynced when the code digest changed.
Seen once: across a runtime-only framework move (same codegen stamp), power-on replays of up to about 3,700 frames
played in sync both ways (old on new, new on old), with no differing pages and equal end cycles.
For tests, use a frame-anchored input schedule, a determinism probe and a build-to-build equivalence gate
(ram-equivalence.md); for players, ask the
framework maintainers what replay compatibility is promised (`docs/PLAYER_REPLAYS.md`, `docs/TAS_CHECKPOINTS.md`).

## Other

- Lighting and shadow enhancements, modern movement: no lessons yet. Mouse aim: one port's approach, later ported to
  its sibling game, is in input-latency-loading.md.
- Linux/macOS/Steam Deck builds: the source port shipped and play-tested Windows zips only; other platforms were
  built as source kits but not play-tested.
