# CHECKPOINT 125 — read me first, then TASKS.md

**Written:** 2026-11-29T01:58:26Z · **tests:** all 2 fast checks green (gradle suite: see ship.sh)
**Branch:** `claude/nifty-ride-yn076f` · **builds on:** `92689a2` (this checkpoint is the commit after it)

## Just done
L7 DONE: the PC survey is now a LAG-TIME instrument (64 read-only commands, was 50). Two memory samples bracket the run (uptime-b after vmstat; pressure-late, vmstat-late, uptime-late last) so FACTS.md has a 'Right now' section (swap/fault/refault/stall rates per second, pressure-stall %, battery level+temp+charging, busiest processes from dumpsys cpuinfo, CPU waiting for storage, leftover developer toggles, Battery Saver state, accessibility services, keyboard, whether sm idle-maint/fstrim and cmd package compile/bg-dexopt-job exist) with red flags above the numbers. Allow-list widened minimally (secure settings only two named keys, never the Android ID; tested). tools/test_intake.sh 23 passed (4 new), test_handoff 65/65. tools/adb/README.md says: run WHILE laggy, 2-3 min, download the folder again. NOT yet seen on the real tablet: the formats of dumpsys cpuinfo/battery/power and the sm/cmd package usage text are from Android knowledge; if the first real FACTS.md shows an empty Right now line, fix the regex in tools/intake.py right_now() against the raw section.

## Do this next
WAIT FOR THE OWNER (nothing else is pending in code). Expected: (a) their reaction to research/VERDICT_2026-11-29.md and a GO or NO-GO on v0.4.0 (TASKS L6: report adds time taken/battery level/charging/battery temp/Battery Saver + guarded shortcut buttons to the ROM's Memory, Running services, Battery optimisation, Data usage screens; read-only, no permission, no service; implement in SystemReader/ReportText/MainActivity, unit-test the pure parts, lint, then bash ship.sh + dispatch android.yml ONLY after they say go AND have told us how v0.3.1 behaved); (b) the lag-time capture (L5): Copy report + new PC survey while laggy -> bash tools/intake.sh <file>, read research/tablet/LATEST.md red flags first, git add research/tablet, write research/BASELINE_<date>.md with the cause, then choose levers from VERDICT section 5 and ask the owner to approve a named list; (c) the pasted Copy list from What uses my storage (ST3). Standing: no killing, no resident process, do not touch animation scales, Battery Saver and DuraSpeed only as owner-run A/B (research/BOUNDARIES.md).

*(resuming? CLAUDE.md's "FIRST ACTION OF EVERY SESSION" says how; the briefing is tools/resume.sh. Do that first, or autosave may stay off all session.)*

## Uncommitted right now
    (nothing — the tree is clean as of this checkpoint)

## Last ten checkpoints
```
  34f6c1c ckpt 124: Owner request 4 (2026-11-29) ANSWERED in research/VERDICT_2026-11-29.md: no ki
  5df7654 ckpt 123: Release v0.3.1 PUBLISHED by Actions run 43117009887 (https://github.com/tjshea
  39f0cb5 ckpt 121: Release v0.3.1 DISPATCHED: Actions run 43117009887 (android.yml run_number 6) 
  5e06136 ckpt 120: gated v0.3.1 (code 4) and pushed it: handoff self-test, unit tests and the ver
  5c9cc43 ckpt 111: Release v0.3.0 PUBLISHED by Actions run 43116255076 (https://github.com/tjshea
  43d8978 ckpt 109: Release v0.3.0 DISPATCHED: Actions run 43116255076 (android.yml run_number 5) 
  39bb7c8 ckpt 108: gated v0.3.0 (code 3) and pushed it: handoff self-test, unit tests and the ver
  b50c304 ckpt 107: ST2 coded and verified locally: v0.3.0 'What uses my storage' (StorageActivity
  ec0549f ckpt 99: ST1 done: the PC survey now also answers what fills the storage. 50 read-only c
  57c2a4e ckpt 94: The owner pasted the v0.2.0 Copy report: first real run on the tablet (installe
```

(14 automatic checkpoint(s) since the last deliberate one — the
session was still mid-step. `git diff` against it shows what changed.)
