# OS Rebuild Roadmap - E-M1 Mark III

Draft, 2026-12-19.

Goal: build a replacement camera OS that owns everything above the hardware
drivers first, then gradually owns the drivers too. Development happens on the
real camera; the emulator is the classroom. Basic camera functions come first,
features after.

This roadmap is a ladder of small, reversible rungs - not a plan to write the
whole OS in one go. Every rung is a flashable patch with an acceptance test.

## Principles

1. **Reversibility first.** Every build flashed to the camera must be
   recoverable with the SD card updater (`DCOLYMP/E1399999.BIN`). Keep one
   untouched stock card and a stock restore image at all times.
2. **One rung per flash.** Each milestone = one patch, one purpose, one test.
3. **Safe mode.** Your code runs only when asked for: hold a button or put a
   file on the SD card to boot stock. One branch, always tested.
4. **Flight recorder.** Before anything risky, write progress to the SD card
   (or a settings-bank slot) so a boot loop still says where it died.
5. **Stock is the oracle.** When behaviour is unclear, run stock in the
   emulator and compare - the camera is the judge, the emulator is the
   classroom.
6. **Never touch the recovery path** (boot chain, updater) until a hardware
   recovery method (JTAG/etc.) is proven.
7. **Document every finding** with addresses, confidence and stock-vs-inferred
   separation - the habit this repo already has.

## Where the project starts

Already available: unpacked stock firmware and byte-identical repack, MN103
disassembler, `mn10300-elf` binutils (`as`, `ld`, `objdump`), Ghidra project,
OM-Emu that boots the real firmware, patch pipeline and mod builder, deep maps
of the MODE/settings system, menus and Art pipeline.

Missing: a C compiler for MN103, a linker script/build for standalone code,
a driver API inventory, a takeover point, and low-level programming experience
(which the early phases deliberately build).

## The ladder

### Phase 0 - Foundations

Scale: weeks.

Goal: know the machine well enough to stand on it safely.

Learn: CPU, RAM, ROM/flash, cache, MMIO, interrupt, vector table, stack,
calling convention, main loop.

Do:

- [ ] "Hello, CPU": write a ~10-instruction MN103 program, assemble it with
      `mn10300-elf-as`, inspect every byte with `objdump`.
- [ ] Read one known function in `work/main_runtime.bin` and explain it.
- [ ] Recovery drill: re-flash the camera's current firmware through the card
      updater, confirm it boots. Write the procedure down.
- [ ] Safe hook: own assembly runs after stock init, writes a marker, returns
      to the stock UI.
- [ ] Boot log: hook writes a line to the SD card before returning.

Done when: the safe hook runs on the camera, stock still boots, and the
restore path has been tested once.

### Phase 1 - Hello, camera

Scale: weeks.

Goal: your code controls what the user sees and presses.

- [ ] Draw pixels through a stock display driver entry point.
- [ ] Read every button.
- [ ] Own main loop: stock menu never starts; your screen and key handling.
- [ ] Safe-mode bypass tested (hold a key -> stock boots).

Done when: the camera powers into YOUR screen, keys work, and holding a key
at power-on boots stock instead.

Learn: MMIO, calling stock code, task context, event loop.

### Phase 2 - Mini kernel

Scale: weeks to months.

Goal: your own scheduling primitive.

- [ ] Timer tick and your own interrupt handler.
- [ ] Two tasks with a context switch.
- [ ] Message queue between tasks.
- [ ] Your scheduler runs beside stock driver tasks.

Done when: two independent tasks (e.g. two blinking elements) plus key events
delivered by your scheduler, and the camera still works.

Learn: context switch, interrupts, per-task stacks, synchronization.

### Phase 3 - Services

Scale: months.

Goal: the OS stops being a toy and starts being useful.

- [ ] Settings read/write through the MODE system.
- [ ] File I/O: log and config files on SD.
- [ ] Battery/power/metering readout.
- [ ] Driver inventory: table of every stock driver entry point and the kernel
      services it depends on (this decides how drivers get reused).

Done when: your shell shows settings, edits one, persists it, and writes logs.

Learn: APIs, data structures, persistence, resource ownership.

### Phase 4 - Basic camera

Scale: months.

Goal: **the** milestone - boot to my UI, live view, press shutter, save one
photo, replay it.

- [ ] Live view on your screen.
- [ ] Shutter press -> capture -> save using the stock imaging path.
- [ ] Playback of the saved photo in your UI.

Done when: one photo taken and viewed entirely through your OS.

Learn: pipeline, buffers, timing.

### Phase 5 - Driver ownership

Scale: months.

Goal: replace stock drivers one at a time, easiest first:
keys -> SD -> display -> power/metering -> ... -> sensor/ISP last.

For each driver: document its registers, write your own, A/B against stock.

Done when: at least the key and SD drivers are yours and the stock ones are
unused.

Learn: hardware registers, DMA, timing, datasheets.

### Phase 6 - Own kernel

Scale: long haul.

Goal: replace the uITRON kernel entirely; your drivers run as your tasks.

Done when: stock kernel unused, camera still takes photos.

Learn: kernel design, deeply.

### Phase 7 - Own boot chain

Scale: long haul. Gate: a proven hardware recovery method.

Goal: own loader, own update path, and eventually the ARM-side image.

Not started until recovery is possible without Olympus' updater.

## Parallel tracks

- **Learning:** one concept per phase, an exercise before each new rung.
- **Toolchain:** get a C compiler for MN103 (old GCC in a Linux container is
  the most reliable route), linker scripts, build system. Background quest -
  don't let it block Phase 0/1.
- **Emulator:** boot tracing, A/B regression scenarios, hardware model reading.
- **Documentation:** every finding goes into `REVERSE_ENGINEERING_INDEX.md`.

## Near-term sprint (next 5 steps)

1. Recovery drill - re-flash current firmware, confirm boot, write down the
   procedure.
2. Hello, CPU - assemble and inspect a 10-instruction program.
3. Safe hook - own code runs on camera, logs to SD, returns to stock.
4. Disassemble the updater string references (`DCOLYMP` at `0x604e4bd9`,
   `E139` at `0x60f1c0b8`) to learn who reads them.
5. Start the C toolchain quest in the background.

## Out of scope for now

- The compressed/unknown blobs in block 0.
- The ARM Cortex-A9 Linux side (Wi-Fi, OI.Share) - separate world.
- Boot chain and update path (protected until Phase 7).
- Sensor/ISP internals - last, hardest.

## Open questions

- Where does the OK-at-power-on check live - boot ROM or a loader region the
  update file doesn't overwrite?
- What is the exact takeover point (after drivers init, before stock UI)?
- Which stock driver entry points are safe to call from own code?
- Is there a UART or debug sink for the main CPU?
