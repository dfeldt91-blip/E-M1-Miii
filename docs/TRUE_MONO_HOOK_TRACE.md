# True-monochrome hook trace for Custom six-slot split

Status: **research only; no firmware built or flashed.** This records why there
is currently no byte-safe true-mono candidate. Desaturation/near-mono routes are
closed by user decision; see
[CUSTOM_SIX_SPLIT_NEAR_MONO.md](CUSTOM_SIX_SPLIT_NEAR_MONO.md).

## Requirement

Custom's six existing `0xd3` entries should be split so that GUI values `2`, `5`
and `3` render through **true pipeline-5 Monotone**, not an HSL/desaturation
approximation. The write path, registry records, new SIDs and the seven main
Picture Mode profiles must remain untouched.

## Camera results already known

| Build | Result |
| --- | --- |
| `0x3402` | Boots, six labels/settings work, but all six render in colour. |
| `0x3403` | Late key/filter rewrite at `0x603def82`; boots and settings work, but all six still render in colour. |
| `0x3404` | Saturation `-5` data change; only minimal colour when Saturation is not `-2`; rejected by user. |

## Render path findings

The only camera-proven render-changing hook remains:

```text
0x603def9a:  dc 66 6a cf ff   JMP 0x600d5a00   ; CODE6
resume:      0x603def9f
stock:       cd 8f fd f0 60   CALL 0x603ded29
```

`0x3403` bypassed that path by jumping from `0x603def82` to `0x600db000` and
then into the generic body at `0x603defc5`. It rewrote only the selector key and
filter. This is insufficient because the generic path consumes upstream request
state, including object fields `+1800`, `+1804`, `+1808`, `+1809` and `+1816`.
The `0x6053e004` / `0x6053e204` tables are picture-mode name/EXIF tables; a key
rewrite can change naming/EXIF without changing the image render block.

The exploratory hook at `0x600d5a5b` was also checked:

```text
0x600d5a5b stock:      dc 44 95 30 00   JMP 0x603def9f
0x600d5a5b candidate:  dc a5 55 00 00   JMP 0x600db000
```

Its 73-byte stub decodes correctly but is the same class as `0x3403`: it forces
key `5` and resumes the generic path, bypassing CODE6. It is **rejected**; do
not flash it.

## Upstream field writers

A follow-up trace found two concrete writers for the unresolved request fields:

```text
0x602a1538  fa 15 08 07   MOV d1,(1800,a1)
0x602a1540  fa 15 0c 07   MOV d1,(1804,a1)
```

Their stack slots are seeded earlier in the same function:

```text
0x6029e317  42 5c        MOV d0,(92,SP)   ; from MOVHU (508,SP), sign-extended
0x6029e343  4a 60        MOV d2,(96,SP)   ; from MOVHU (520,SP), sign-extended
```

The containing function starts at `0x6029dc86`; its call site is
`0x6029c022`. Therefore `+1800` and `+1804` are computed from caller-supplied
SCP/UI setting values, not fixed pipeline constants. There is no single static
“true mono” byte pair that a late hook can safely write.

## Virtual IDs and mono controls

| Custom base | Virtual IDs |
| ---: | --- |
| `2` | `0xc0..0xc3` |
| `5` | `0xc4..0xc7` |
| `3` | `0xc8..0xcc` |

These IDs are already distinct. Copying GUI `3`’s mono cell definitions into
GUI `2`/`5`’s own `0xc0..0xc7` rows could avoid aliasing **if** the remap rows
are also extended/repurposed so Color Filter `0xd1` and Monochrome Color `0xd2`
resolve for those base values. Pointing GUI `2`/`5` at GUI `3`’s list or reusing
`0xc8..0xcc` would alias shared settings and cause cross-talk.

EXIF is driven by the render/picture-mode key (key `5` → `0x100` Monochrome). SCP
cell changes alone do not make EXIF monochrome.

## Conclusion

There is **no statically proven byte-safe true-mono hook** under the current
constraints. The CODE6-preserving hook is the only viable class, but its exact
request-state writes depend on runtime/caller-supplied settings and require a
runtime trace or a properly assembled diagnostic build.

No speculative candidate should be flashed. Any next build must be explicitly
approved and must be described honestly as a diagnostic, not a final true-mono
solution, unless the render state is actually proven.
