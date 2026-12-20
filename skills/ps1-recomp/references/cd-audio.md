# Discs with CD audio tracks

Some games play their music as normal audio tracks on the disc (CD-DA), not as XA or sequences. The dump is
then one data track and several audio tracks, often one `.bin` each. Tested on one port with several audio tracks.

## Recognise and check the dump

- The `.cue` lists `MODE2/2352` for track 1 and `AUDIO` for the rest. The `.cue` and all its files stay together, also
  in the copy the project uses.
- The disc's own file table can list the audio tracks as files (the XA attribute has a bit for CD-DA). Their extents lie
  past the end of track 1. Comparing those start sectors with the `.cue` proves the track order and the gaps
  without an outside database. `scripts/extract_disc.py` skips such files and prints them.
- **A complete hash of track 1 says nothing about the music.** The identity digests in the project's config cover the data
  track. In the framework version used, `verify-disc` accepted a dump without any music file, and the runtime replaced
  a cue with missing files by its data track: the game ran, silently. Set the disc's layout fingerprint under
  `[game] required_disc_fps`, not only under `[netplay]`, and test the refusal. On the fork thypirate/psxrecomp the setup
  tool also names the missing files.
- Test with copies of the dump (hard links are enough, except for the file you cut): complete, one track missing, all
  audio missing, last track cut short, data track alone. Try each through `verify-disc`, `generate`, a direct start
  and the launcher. A layout check does not find changed bytes inside an audio file; say so.

## How the game plays a track

Usually: read the table of contents, set the drive mode to CD audio with auto pause and report, play from the start
of a track, and start the next one when the "data end" interrupt arrives. So the port needs the table of contents, play,
auto pause, reports and data end. The choice of track may be random, or depend on something odd such as the draw
buffer number. Do not expect the same track in two runs.

## Check the music without hearing it

Test runs are muted, so compare bytes:

1. Save the CD input with the debug server (`audio_wav` with `tap: 1` in the version used).
2. Take a slice from the middle of the capture and search for it in the audio track files. An exact match
   proves the track, the order and the level in one step.
3. For the end of a track, capture across the change and match both sides against the disc. Polling the game's own
   "playing" flags missed the change.

Beetle's server had only tap 0 (the mixed output) filled, so this check does not work there.
