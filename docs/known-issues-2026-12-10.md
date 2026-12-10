# Checkpoint and machine anomaly log (2026-12-10)

> Purpose 1: pick up where we left off if a session dies.
> Purpose 2: record a **machine problem unrelated to the code**, so nobody on the team
> spends a day hunting a bug that is not there.

---

## 1. Progress

| Item | Status |
|---|---|
| Seven modules under `src/` | done |
| `build.py` -> `Team28.py` (691 lines, sha1 `1cc09ce484cd`) | done |
| Rule cross-check | **300 games, 0 differences** (includes the incremental hash comparison) |
| Node rate / depth | about 260k nodes/s; depth 4-5 (v0.1 was 100k/s and depth 3) |
| `tools/` cross-check, self test, bench | done |
| `tools/league.py` (version match runner) | **not written** |
| README | done, English |

**Next**: (1) run the 2000-game cross-check on a stable machine, (2) write `league.py` and
compare v0.1 against v1.0 in both directions, (3) report section 2.

---

## 2. Machine anomaly: random memory corruption

### Symptom

The same stress script, run repeatedly, produces three outcomes **at random**:

| Outcome | Frequency (1.5 s budget, 6 runs) |
|---|---|
| Normal exit | 4-5 |
| `TypeError: 'int' object is not iterable` inside a `for t in line` loop that **cannot fail** | 1 |
| Access violation (0xC0000005 / exit 139) | 1 |

One run reported `'<=' not supported between instances of 'int' and 'code'` — the integer
constant `SIZE` was read as a **code object**.

### Ruled out

| Suspect | How it was tested | Result |
|---|---|---|
| Our new code | v0.1 (untouched since 12-05) under the same load | fails the same way |
| Python version | 3.13.17 system / 3.13.12 managed / **3.12.10 freshly unpacked** / 3.14 | all fail, 15-25% |
| Bytecode cache | cleared `__pycache__`, ran with `-B` | still fails |
| Command sandbox | PowerShell, then the sandbox fully disabled | still fails (2/12) |
| Garbage collector | `gc.disable()`, 12 runs | still fails (2/12) |
| Python heap overflow | `PYTHONMALLOC=debug` + `-X dev`, 4 runs | passed, no heap damage |
| RAM modules | 2 GB x three patterns, **compared against an expected hash**, not against itself | identical |
| Hardware error log | `WHEA-Logger`, 7 days | no records |
| XMP / overclock | RAM runs at 4800 = JEDEC baseline | not overclocked |
| Whole-system stability | Node.js, same allocation intensity, 25 s x 3 | all normal |
| **Pure Python, no project code** | recursion + tuples/lists/sorting + exceptions, 20 s x 3 | **segfault on the first run** |

The last row is decisive: pure Python with no project code crashes, while Node does not.
The problem is not these `.py` files.

### After a reboot (10:30)

| Time | Load | Result |
|---|---|---|
| before reboot | `bench 0.8s` x 12 | 2-3 failures |
| after reboot | `bench 0.8s` x 12 | **0** |
| after reboot | `bench 1.5s` x 8 | 1 failure, same symptom inside `features` |
| after reboot | sentinel self-check x 20 (verified `RAYS` / `NB` / `SIZE` were not rebound) | 20 pass, sentinel never fired |
| after reboot | `verify_rules 2000` | **crashed inside the standard library `copy.py`**: `append` became a `str` |

The last row matters: **even Python's own `copy` module gets corrupted.** That closes the
"our code has a bug" line completely.

A reboot lowering the rate means a **runtime state** is involved (a driver, an injected
component, or a dirty state in system memory management). Pure hardware failure does not
improve after a reboot.

### Recommendations, by cost

1. **memtest86** from a USB stick, at least 4 passes. A reboot easing the symptom suggests
   it may not be the RAM, but only memtest closes the question.
2. **Run a single module at a time.** The two modules differ in model
   (`M425R2GA3BB0-CQKOL` / `MTC8C1084S1SC48BA1`); pulling one localises the fault at once.
3. **Add a Defender exclusion** for `assessment4004`. `MsMpEng.exe` crashed twice on its
   own this week, and a filter driver touching process memory is a known source of this
   pattern. This changes system settings; think before doing it.
4. **Final verification on another machine.** The stability conclusion before submission
   must come from a machine that is not this one.

---

## 3. Verification on another machine

```bat
python -B build.py
python -B tools\verify_rules.py 2000 60
python -B tools\bench.py 1.0 3
python -B tools\play_test.py 20
```

All four passing (0 differences, depth >= 4, 100% wins) means the code itself is fine.

---

## 4. Crash history of this machine (hard evidence)

Exported from `C:\Windows\Minidump` and `C:\ProgramData\Microsoft\Windows\WER`.

**Eight dump files, the earliest 2026-07-21, the latest 2026-12-10.** This machine was
already crashing four months before the project existed.

| Record | Count | Meaning |
|---|---|---|
| **0x3B** SYSTEM_SERVICE_EXCEPTION, parameter 1 always **0xC0000005** | **6** | access violation in kernel mode while servicing a call |
| 0xEF CRITICAL_PROCESS_DIED | 2 | a critical process was killed |
| 0x141 VIDEO_ENGINE_TIMEOUT | 1 | GPU engine timeout (`WATCHDOG-20260901`) |
| 0x0 | 1 | unclassified |

Fault addresses of the six 0x3B crashes (ASLR differs per boot, so only the low 16 bits compare):

```
fffff80647947991     low 0x7991
fffff80083997991     low 0x7991   <- same offset as the line above
fffff8068548f41d     low 0xf41d
fffff8029f81dfe8     low 0xdfe8
fffff8077e6470ea     low 0x70ea   <- the 12-10 01:44 crash
fffff800787a3dbf     low 0x3dbf
```

**Two crashes land on the same in-module offset `0x7991`** (a 1-in-65536 coincidence). At
least part of the crashes therefore repeat the same code site, which fits "something hands
a corrupted pointer to a hot routine" better than "any instruction may fail".

User mode in the same period: `python.exe` raises `0xC0000005` (exit 139), plus impossible
`TypeError`s (an `int` iterated as a tuple, a `with` opcode run against a plain function).
**The same class of access violation in kernel mode and user mode is this machine's
clearest signature.**

### Relation to the project

**None.** The crash records start in July; the project was created on 12-05. Therefore:

- do not treat random crashes as code bugs
- verification on another machine remains the only reliable source of a conclusion
- to go further, recover the faulting module names (BlueScreenView or WinDbg `!analyze -v`)
  and then decide between RAM and drivers

---

## 5. Retest at 15:00: failure rate rises with accumulated load

The same scripts, the same day, different hours:

| Time | Task | Result |
|---|---|---|
| 13:20 | `bench 0.98 / 1.60` | **5 / 5 crashed** |
| 15:07 | `selfplay 2 20` | **5 / 5 passed** |
| 15:07 | `play_test 2` | **4 / 4 passed** |
| 15:10 | `verify_rules 2000` | crashed, then **passed on the retry (5 s)** |
| 15:15 | `play_test 20` | **3 / 3 crashed** (best run reached 12 games / 100 s) |
| 15:20 | `play_test 4`, five separate processes | **1 / 5 passed** (crashed at 0 s, 3 s, 20 s, 25 s) |

**The pattern is not uniform randomness: the longer it runs, the worse it gets, and it
recovers after cooling down.**

13:20 all crashed -> one hour idle -> 15:07 all passed -> 15 minutes of continuous runs ->
15:20 crashed again. That curve fits a **thermal or power-delivery degradation**, the known
public issue with 13th-gen HX parts.

### What is actually possible

| Task size | Example | Duration | Feasible |
|---|---|---|---|
| short (<= 5 s) | `verify_rules 2000`, `check_complete` | 5 s | yes, on a cool machine |
| medium (20-40 s) | `selfplay 2`, `play_test 2` | 25 s | only right after boot or a cooldown |
| long (>= 100 s) | `play_test 20`, match runner, parameter sweeps | 100 s+ | **no** |

**Parameter tuning, match runs and ablation tables cannot be done on this machine.** Retrying
makes it worse, it is not a matter of persistence.

---

## 6. Thermal test at 17:48: thermals are NOT the cause

A 12-minute burn with 32 processes (pure floating point, no allocation), monitored with
LibreHardwareMonitor logging every second.

| Time | Min | Mean | Max |
|---|---|---|---|
| 17:48 (start) | 34.0 | 57.3 | 95.0 |
| 17:50 | 81.0 | **88.3** | 97.0 |
| 17:52-17:58 | 77-78 | **85.0-85.5** | 94.0 |
| 18:00 (stop) | 46.0 | 71.2 | 94.0 |
| 18:02 | 46.0 | 52.9 | 75.0 |

The temperature reaches a plateau in two minutes and does not move for ten. Per-core peaks:
P-Core #2 97, P-Core #7 96, P-Core #4 94, E-Cores 85-94. **Maximum spread across cores 12 C.**

| Criterion | What degraded liquid metal looks like | This machine |
|---|---|---|
| one core far hotter | 20-30 C above its peers, hitting 100 first | hottest is only **12 C** above the coolest |
| hits 100 C | frequent, with hard throttling | peak **97 C**, never 100 |
| mean at full load | 95 C+ | **85 C**, with the fan already at full speed |

**Conclusion: cooling is fine, liquid metal has not pumped out, and thermals are excluded.**
Stronger still: **12 minutes of full load produced zero crashes**, while `play_test 20` dies
within a minute. If heat were the trigger, that burn would have killed it.

A 60-second allocation-only stress (8 processes, roughly 600M objects each) also survived,
so allocation volume is not the trigger either.

### What remains

| Suspect | For | Against |
|---|---|---|
| marginal RAM | crashes are `0xC0000005`, kernel mode included | pattern test passed; allocation stress passed |
| CPU cache / ring bus degradation (13th gen) | persists across six OS builds over four months | thermals normal; pure load does not crash |
| a driver or filter driver | `MsMpEng.exe` crashed twice; a `0x141` GPU timeout exists | plain and synced folders fail at the same rate |

The cheapest experiment that separates them: **pull one RAM module and rerun the same
tests**, then the other. Both failing on either module means the RAM is not at fault.

Note: the `0x141` record is a **GPU** engine timeout. The "game dies after half an hour"
report is more likely that line than the CPU, and it also fits the earlier broken brightness
slider, which is the same discrete-GPU-only mode issue.
