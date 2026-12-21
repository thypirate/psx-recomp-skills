# Finding the sites in another game: signatures

`assets/signatures.json` holds instruction templates (3-8 instructions; the VSync wait needs 13) for 68 engine
sites, written from Syphon Filter 3 (USA) and checked against Syphon Filter 2 (USA, disc 1); four were written later
from the SF2 port and checked against SF3. The file holds no game bytes: only instruction descriptions with
wildcards. `scripts/find_sites.py` searches a boot EXE or an overlay for them.

```bash
python3 -I scripts/find_sites.py SCUS_944.51                       # PS-X EXE, load address from its header
python3 -I scripts/find_sites.py INIT.OVL --raw --load BASE        # headerless overlay at its load address
python3 -I scripts/find_sites.py SCUS_944.51 --area widescreen --dis 6   # one area, with disassembly around hits
python3 -I scripts/find_sites.py SCUS_944.51 --json > sites.json
```

Run it with `-I`: the input is disc data. Keep its output in the project's gitignored analysis folder.

## Pattern format

- A pattern is a list of instruction templates in the script's own disassembly syntax, matched against
  consecutive instructions: `"addiu a3,zero,0xc8"` is exact, `"lui v0,*"` takes any value, `"sw v1,*(sp)"` any
  offset, `"jal *"` any target, `"*"` any instruction. Registers by name, immediates in hex (signed for
  `addiu`/`slti`/loads/stores, unsigned for `andi`/`ori`/`lui`), GTE registers `gteN` / `gtecN`, GTE commands by
  name (`rtpt sf1,lm0`). `--dis N` prints a hit in the same syntax.
- Wildcarded: jump and branch targets, `lui` halves and the matching low halves (game addresses), and registers
  that differ between games. Kept: mnemonics, registers, stack offsets and the immediates that carry meaning
  (`0xc8`, `0xc3`, `+-0xc0`, `0x400`, `0x3fff`, the x1.375 shift sequence, the level-count bound).
- `site_offset` is the site's byte offset from the pattern start. It can be negative: a function entry is found
  by the end of its prologue.
- `expect_count` is how many hits the engine has (1 for most; 3 for the copied origin tests; the linker-stub
  family is counted per build, so it shows AMBIGUOUS with a different count).
- `variant_of` marks another game's form of a site: no hit is normal there (`-`).
- `refs` decode a `lui` + low-half pair inside the pattern into a data address, so the script prints the game's
  own address for the state word, fog word, far-limit word and primitive work pointer.

Statuses: OK (expected count), MISSING, AMBIGUOUS (more hits than expected), PARTIAL (fewer), `-` (variant absent).

## Confirming a hit

A match is a candidate, not a fact. Before hooking:

1. Disassemble around it (`--dis N`) and check that the function looks the same as in [renderer.md](renderer.md).
2. Observe it: an execution or write trace at that address in the matching game state (gameplay for renderer
   sites, title for loader sites).
3. Register the hook on the exact instruction word printed by the script, so a different disc fails loudly.

Confidence in the JSON is about the **SF3 role**: high = hooked in the SF3 port or an observed lesson; medium =
role from notes or disassembly only; low = an experiment site (firm camera) whose callees were not re-checked.
The two right-stick sites are high since the right-stick camera shipped in SF3 and was ported to SF2 on them:
`right_stick_a` is the camera update's eye compute call, `right_stick_b` its direction compute call.

## Results on Syphon Filter 2 (USA, SCUS_944.51)

53 of the 60 SF3-form signatures hit (the linker-stub family with its own per-build count; both character
renderers match the Gouraud entry and `lwc2` fetch patterns, so those two show 2 hits), and all four SF2-form
variants hit. Run on the SF3 EXE, all 60 SF3-form signatures hit and the four SF2 forms are absent, as expected.
The SF2 widescreen, near-clip, character-geometry and 60 fps modules hook these sites and were confirmed at run
time (hook counters in gameplay) and in a playtest. Matches checked side by side were the
same code apart from wildcarded fields: world RTPT loop, world-polygon hook, quad links, origin tests, character
small-triangle keep (0xC3 in both), renderer select by bit 0, VSync wait (same globals), size bounds
+-0xC0, self-modifying-code writer, camera objects, eye writers, right-stick sites, level wrap, far-model select.

What differs (observed in the SF2 EXE):

- **World vertices are not packed.** After RTPT SF2 stores SXY with `swc2` into 12-byte records; polygons load
  them with `lwc2` before NCLIP (signature `world_sxy_lwc2_var`). The off-screen flag compares `|SX|` with a
  scratchpad halfword at `+0x3A0`, not the constant 200 (`world_offscreen_bound_var`). That bound is computed when
  the renderer starts from `addiu t1,zero,0xC0`, scaled and clamped below 0x400. For SF2 widescreen, widen that
  bound or the 0xC0, not a constant in the vertex loop. The SF2 port hooks the store of that bound
  (`world_offscreen_bound_store`, the same code exists in SF3). PGXP needs no packed-field tracking for SF2 world
  geometry.
- **Same-side flag test and facing test** at the SF3 places do not exist in SF2 (inferred: added in SF3). SF2 drops
  a polygon when the sum of its vertices' off-screen flags shows all flagged (`world_flag_sum_drop_var`), and
  branches on the NCLIP result with no `mtlo zero` before it (`world_facing_branch_var`); both are hooked by the
  SF2 near-clip port.
- **Flat character renderer** has a different prologue: both SF2 renderers match the Gouraud entry pattern, and
  both fetch SXY with `lwc2` (no packed fetch). Tell them apart with `char_renderer_calls` (the call
  order picks Gouraud or flat, as in SF3).
- **Globals**: `$gp` differs. The fog word, far-limit word and the pacing words sit at the same `$gp` offsets
  in both. The word the main loop switches on sits at a different offset; its SF2 values are not observed yet.
- Level table bound: 0x2B (43 levels) in SF2, 0x27 (39) in SF3. Initial vblanks per frame is 3 in both EXEs
  (inferred: SF2 also runs at 20 fps).
- Strings: both EXEs name INIT, TITLE and MOVIE `.OVL`, `%s.OVL`, `\%s\%s.BIN;1`, the HOG files and
  `SLF/VLF/DLF.RFF`. SF2 has no TITLE2 and adds `\MPLAYER\MPTITLE.HOG`.
- All SF2 hits are in the boot EXE; code is shifted down 0x300-0x2800 bytes from SF3.

Not determined for SF2: the FOG pack layout, the level-overlay load base, and the draw offset (192 inferred from
the +-0xC0 bounds).

### Written from the SF2 port

Four signatures came from the SF2 depth-buffer and 60 fps work (area `depth`, plus `world_quad_half`). Each hits
once (`backdrop_far_bucket` twice) in both the SF2 and the SF3 boot EXE, so on these sites the two games run the same
code:

| Signature | Role |
|---|---|
| `backdrop_model_test` | The model loop tests a model's type against the backdrop type before calling the world renderer. |
| `backdrop_type_save` | The world renderer saves the model type's low byte in the scratchpad at its start. |
| `backdrop_far_bucket` | The renderer sends backdrop packets to the far bucket (triangle copy, quad copy). |
| `world_quad_half` | A linked quad becomes the triangle of its second half; the jump that re-links it. |

Run `find_sites.py --area depth` to get the three backdrop sites. Their use is in
[enhancement-sites.md](enhancement-sites.md#sub-pixel-geometry-pgxp-and-near-clip).

### Which signatures the SF2 camera collision hooks

The SF2 camera-collision port found every hook with existing signatures, then compared the code with SF3's side by
side:

| Hook | Signature |
|---|---|
| Record the followed actor's node (collision list call, `a0` = actor) | `actor_collision_call` |
| Snapshot the actor's face list and the pivot (copy of the final camera transform) | `camera_transform_call` |
| Every world polygon, before any culling | `world_flag_sum_drop_var` (not `world_poly_hook`) |
| Object renderer entry (instance, holder field) | `object_renderer_entry` |
| Object triangle, local vertices still in the GTE | `object_tri_stored` |
| Final render-space eye, where the correction is written | `camera_shake_end` |

`world_poly_hook` also matches in SF2, but it sits after the flag-sum drop in the code, so polygons dropped as off
screen (walls beside and behind the camera among them) never reach it (inferred from the code order). The flag-sum
drop is passed by every polygon after its vertices are transformed. The follow object (pivot) has no signature: it
was found from its clear loop and its table in the transform copy loop.

## Sites without a signature

- Fast loading has no code site: it is a runtime predicate on the state word (`game_state_read` gives its
  address) and the CD busy flag.
- PsyQ library code (DMA start, `VSync`, `GsSortSprite`) is skipped: identify library functions by their own
  signatures.
- The firm-camera gameplay gate (a radar function entry) has only a plain prologue: no unique pattern.
- Mouse aim's two sites are not in the file yet. The SF2 port found them by SF3's hook words in the same aim update
  (the same function in both games); the template recipe is in
  [enhancement-sites.md](enhancement-sites.md#input).

## Adding a site

Take 3-8 instructions around the site from the game where you confirmed it (`--dis` prints them in template
syntax), replace the fields listed above with `*`, check it matches exactly once there, run it on the other
games, and record per game the address and whether the surrounding code is the same. Never put instruction words,
hex dumps or other bytes from a disc into the shared signature file; keep those in the game project's gitignored
notes.
