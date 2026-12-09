"""Simulated-clock test of main.py's lamp limits, no hardware needed:

    python3 acquisition/pico_firmware/test_limits.py [acquisition/pico_firmware/main.py]

Stubs MicroPython's machine and time modules with a virtual clock, feeds commands to
handle(), and runs the main loop's tick functions in 20 ms steps. Checks that no
command or combination of commands keeps the relay on for more than 5 min at a
stretch, and that the caps refuse what they should. Exit status 1 on any failure.
"""
import contextlib
import io
import os
import sys
import types

SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
clock = {"ms": 0}
log = []  # (ms, state)
tm = types.ModuleType("time")
tm.ticks_ms = lambda: clock["ms"]
tm.ticks_add = lambda a, b: a + b
tm.ticks_diff = lambda a, b: a - b
def adv(ms): clock["ms"] += int(ms)
tm.sleep = lambda s: adv(s * 1000)
tm.sleep_ms = lambda ms: adv(ms)
mach = types.ModuleType("machine")
class Pin:
    OUT = 1
    def __init__(self, *a): self.v = 0
    def on(self): self.v = 1; log.append((clock["ms"], 1))
    def off(self): self.v = 0; log.append((clock["ms"], 0))
mach.Pin = Pin
sys.modules["time"] = tm; sys.modules["machine"] = mach
src = open(SRC).read().rsplit("\nmain()", 1)[0]
g = {"__name__": "fw"}
exec(compile(src, SRC, "exec"), g)

def cmd(line):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        g["handle"](line)
    return [l for l in out.getvalue().split("\n") if l and not l.startswith("[INFO]")]

def run(ms, keepalive_every=None):
    out = []
    t_end = clock["ms"] + ms; last = clock["ms"]
    while clock["ms"] < t_end:
        adv(20)
        if keepalive_every and clock["ms"] - last >= keepalive_every:
            out += cmd("lamp on"); last = clock["ms"]
        o = io.StringIO()
        with contextlib.redirect_stdout(o):
            g["step_pattern"](); g["tick_lamp_keepalive"](); g["watchdog"]()
        out += [l for l in o.getvalue().split("\n") if l and not l.startswith("[INFO]")]
    return out

def longest():
    best, start, prev_off = 0, None, None
    st = 0
    for t, v in log + [(clock["ms"], 0)]:
        if v == 1 and st == 0:
            if start is None or prev_off is None or t - prev_off >= 5000: start = t
            st = 1
        elif v == 0 and st == 1:
            best = max(best, t - start); prev_off = t; st = 0
    return best / 1000

def reset():
    global log
    cmd("lamp off"); adv(10_000); log.clear()

ok = True
def check(name, cond, info=""):
    global ok
    ok &= cond
    print(("PASS " if cond else "FAIL ") + name, info)

reset(); r = cmd("pattern 290000 60000 3"); out = run(1_200_000)
check("train 290/60 x3 accepted and completes", r == [] and "pattern_done" in out, f"{r} {out} longest={longest()}")
check("  longest stretch <= 300 s", longest() <= 300)
reset(); check("pattern 200000 1000 2 rejected (401 s stretch)", cmd("pattern 200000 1000 2") == ["error"])
reset(); check("pattern 301000 10000 1 rejected", cmd("pattern 301000 10000 1") == ["error"])
reset(); check("pattern 290000 60000 4 rejected (1160 s total)", cmd("pattern 290000 60000 4") == ["error"])
reset(); check("pulse 301000 rejected", cmd("pulse 301000") == ["error"])
reset(); check("ping 0 301 301 rejected", cmd("ping 0 301 301") == ["error"])
reset(); r = cmd("ping 0 300 300"); check("ping 0 300 300 runs 300 s", r == ["pong"] and abs(longest() - 300) < 0.1, f"{r} {longest()}")
reset(); r = cmd("lamp on"); out = run(400_000, keepalive_every=1000)
check("lamp on keepalive cut at 300 s", ("lamp_limit" in out or "error" in out) and longest() <= 300.05, f"longest={longest()} errors={out.count('error')}")
check("  lamp on refused right after the limit", "error" in out)
reset(); cmd("pattern 290000 1000 1"); out = run(292_000); cmd("lamp on"); out += run(30_000, keepalive_every=1000)
check("pattern then lamp on within 5 s: cut at the limit", ("lamp_limit" in out or "error" in out) and longest() <= 300.05, f"longest={longest()}")
reset(); cmd("pattern 290000 1000 1"); out = run(292_000); r = cmd("ping 0 100 100")
check("pattern then ping within 5 s: ping trimmed", longest() <= 300.05, f"longest={longest()} {r}")
reset(); r = cmd("lamp on"); out = run(10_000, keepalive_every=1000); r2 = cmd("lamp off"); out = run(5_000)
check("short lamp on/off works", r == ["lamp_on"] and r2 == ["lamp_off"], f"{r} {r2}")
reset(); cmd("pattern 10000 10000 3"); out = run(70_000)
check("square 10/10 x3 completes", "pattern_done" in out and abs(longest() - 10) < 0.1, f"longest={longest()}")
reset(); check("1 s on / 1 s off x400 rejected (one merged stretch)", cmd("pattern 1000 1000 400") == ["error"])
# timing must not drift: the loop notices deadlines late (here every 23 ms), but 200
# phases of 1.5 s must still end at 298.5 s (the last off phase is not run), under the cap
reset(); t0 = clock["ms"]; cmd("pattern 1500 1500 100"); out = []
while "pattern_done" not in out and clock["ms"] - t0 < 320_000:
    adv(23)
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        g["step_pattern"](); g["tick_lamp_keepalive"](); g["watchdog"]()
    out += [l for l in o.getvalue().split("\n") if l and not l.startswith("[INFO]")]
end = (clock["ms"] - t0) / 1000
check("1.5/1.5 s x100 ends on time without drift", "pattern_done" in out and "lamp_limit" not in out and abs(end - 298.5) < 0.05,
      f"ended {end:.3f} s, longest={longest()} {out[:3]}")

print("ALL PASS" if ok else "SOME FAIL")
sys.exit(0 if ok else 1)
