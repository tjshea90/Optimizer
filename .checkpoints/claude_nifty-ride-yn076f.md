# CHECKPOINT 124 — read me first, then TASKS.md

**Written:** 2026-11-29T01:53:55Z · **tests:** all 2 fast checks green (gradle suite: see ship.sh)
**Branch:** `claude/nifty-ride-yn076f` · **builds on:** `6175fee` (this checkpoint is the commit after it)

## Just done
Owner request 4 (2026-11-29) ANSWERED in research/VERDICT_2026-11-29.md: no killer/booster/cleaner/resident app (an ordinary app cannot force-stop; killBackgroundProcesses only kills the caller's own processes from Android 14 - official page - so it does nothing on the owner's Android 16 devices; the Launcher + DuraSpeed + lmkd already do it; cold starts cost more than they save); YES to the read-only lag diagnostic (v0.2-v0.3.1, v0.4.0 adds battery/charging/battery temp/Battery Saver/time + shortcuts to the ROM's Memory and Running-services screens) and to a PC-run reversible tuning kit chosen from lag-time data. Doc holds ranked causes of 'laggy after hours', the owner's 3-step lag test, a 25-row approach table, v0.4.0 spec. Web-checked: could NOT confirm Battery Saver disables launch boost (not claimed); DuraSpeed only described by third parties. Saved the Launcher's 2026-11-05 report as research/tablet/2026-11-05-launcher-report.txt (no personal data; the Android ID stays out of the public repo). TASKS L1-L4 ticked, L5-L7 open. tools/prewarm.sh from the interrupted session was complete and is kept.

## Do this next
DO L7 NOW (TASKS L7): (1) tools/adb/intake-commands.txt: add uptime-b right after vmstat; battery=dumpsys battery; power=dumpsys power | grep -i -E; cpuinfo-recent=dumpsys cpuinfo; top-10s=top -b -n 2 -d 10 -m 20; settings list global|system greps for always_finish/debug/pointer_location/show_touches; settings get secure (4 keys); sm; cmd package; and as the LAST lines pressure-late, vmstat-late, uptime-late. (2) tools/test_intake.sh ALLOWED: dumpsys (cpuinfo|battery|power), top -b -n [12] (-d N )?-m N, sm, cmd package, settings get secure <4 keys only>. (3) tools/intake.py build_facts: a Right now section (rates between vmstat and vmstat-late over uptime-b..uptime-late, PSI some/full avg10/60/300, battery, busiest in dumpsys cpuinfo, debug toggles). (4) extend tools/testdata/intake-sample/optimizer-report.txt + one or two checks in tools/test_intake.sh. (5) bash tools/test_handoff.sh must stay green. (6) tools/adb/README.md: run it WHILE LAGGY, about 2 minutes now. (7) tick L7 in TASKS.md, ckpt. THEN WAIT FOR THE OWNER: their reaction to the verdict, a word on v0.3.1, the lag-time Copy report + survey (L5), the Copy list from What uses my storage. v0.4.0 (L6) only after the owner says go; never release without it.

*(resuming? CLAUDE.md's "FIRST ACTION OF EVERY SESSION" says how; the briefing is tools/resume.sh. Do that first, or autosave may stay off all session.)*

## Uncommitted right now
    (nothing — the tree is clean as of this checkpoint)

## Last ten checkpoints
```
  5df7654 ckpt 123: Release v0.3.1 PUBLISHED by Actions run 43117009887 (https://github.com/tjshea
  39f0cb5 ckpt 121: Release v0.3.1 DISPATCHED: Actions run 43117009887 (android.yml run_number 6) 
  5e06136 ckpt 120: gated v0.3.1 (code 4) and pushed it: handoff self-test, unit tests and the ver
  5c9cc43 ckpt 111: Release v0.3.0 PUBLISHED by Actions run 43116255076 (https://github.com/tjshea
  43d8978 ckpt 109: Release v0.3.0 DISPATCHED: Actions run 43116255076 (android.yml run_number 5) 
  39bb7c8 ckpt 108: gated v0.3.0 (code 3) and pushed it: handoff self-test, unit tests and the ver
  b50c304 ckpt 107: ST2 coded and verified locally: v0.3.0 'What uses my storage' (StorageActivity
  ec0549f ckpt 99: ST1 done: the PC survey now also answers what fills the storage. 50 read-only c
  57c2a4e ckpt 94: The owner pasted the v0.2.0 Copy report: first real run on the tablet (installe
  b3a27aa ckpt 89: P1 done: the PC-side read-only survey kit. tools/adb/intake-commands.txt (45 re
```

(8 automatic checkpoint(s) since the last deliberate one — the
session was still mid-step. `git diff` against it shows what changed.)
