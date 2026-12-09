"""Pico firmware for the thermography setup: switches the halogen-lamp relay.

Commands, one per line on USB serial, sent by acquisition/camera/thermography.cpp:

    ping <frame_index> <duration_sec> <duration_sec>
        Relay on for duration_sec, then off, then reply "pong". This one blocks:
        no other command is read while the lamps are on. frame_index is only
        logged; the duration appears twice for the host's sake, the first is used.

    pattern <on_ms> <off_ms> <cycles>     modulated excitation
    pulse <on_ms>                         one on-pulse, non-blocking
        Runs in the background: the loop keeps reading commands, so the host (or a
        "pattern stop") can interrupt it. The relay is switched on and off by the
        loop; when the pattern finishes the relay is switched off and the firmware
        replies "pattern_done" and "pong" - the host watches for "pong" while it
        keeps grabbing frames. Bad arguments: "error".

    lamp on    relay on, reply "lamp_on". A keepalive: without a repeat within
               LAMP_KEEPALIVE_MS the relay switches off by itself, so a crashed
               host or a pulled cable never leaves the lamps on.
    lamp off   relay off, reply "lamp_off". Cancels a running pattern.
    pattern stop   cancel a running pattern, reply "pattern_stopped".

Safety: no single on-stretch may exceed MAX_ON_STRETCH_SEC (5 min) - a "ping", a
"pulse", one "on" phase of a pattern (phases separated by less than MIN_BREAK_MS
count as one stretch), and a "lamp on" keepalive run. Commands are checked against it
when they arrive, and a watchdog on the relay itself switches the lamps off (reply
"lamp_limit") if any combination of commands reaches it. MAX_HEATING_SEC caps the total relay-on time
of one command and MAX_PATTERN_SPAN_SEC its span, so a typo on the host cannot run
the lamps for long. Uploading this file restarts the board, and boot leaves the
relay off.
"""

import select
import sys
import time

from machine import Pin

RELAY_PIN = 15  # GPIO15 drives the lamp relay

# Longest continuous relay-on time, for any command: the lamps are never on for more
# than 5 minutes at a stretch.
MAX_ON_STRETCH_SEC = 300

# An off phase shorter than this does not end a stretch: the on phases around it count
# as one continuous stretch.
MIN_BREAK_MS = 5000

# Upper bound on the total relay-on time of one command (a pattern of several
# stretches, each within MAX_ON_STRETCH_SEC).
MAX_HEATING_SEC = 900

# Longest pattern the firmware accepts, from the first switch-on to the last.
MAX_PATTERN_SPAN_SEC = 1800

# "lamp on" keeps the relay on only this long unless it is repeated.
LAMP_KEEPALIVE_MS = 3000

MAX_LINE = 64  # longer input is noise; drop it

PATTERN_TICK_MS = 20  # loop poll interval while a pattern runs; phase deadlines don't drift with it

class Relay:
    """The lamp relay, tracking continuous on-stretches. A stretch starts when the relay
    switches on after at least MIN_BREAK_MS off; a shorter break continues it. Every
    command switches through this, so watchdog() bounds every stretch, however the
    commands are combined."""

    def __init__(self, pin):
        self.pin = Pin(pin, Pin.OUT)
        self.pin.off()
        self.is_on = False
        self.stretch_start = None  # ticks_ms when the current stretch began
        self.off_at = None         # ticks_ms of the last switch-off

    def on(self):
        now = time.ticks_ms()
        if not self.is_on:
            if self.off_at is None or self.stretch_start is None or \
                    time.ticks_diff(now, self.off_at) >= MIN_BREAK_MS:
                self.stretch_start = now
            self.is_on = True
        self.pin.on()

    def off(self):
        self.pin.off()
        if self.is_on:
            self.off_at = time.ticks_ms()
        self.is_on = False

    def stretch_left_ms(self):
        """Milliseconds the relay may still stay on in the current (or a resumed) stretch."""
        now = time.ticks_ms()
        if self.stretch_start is None:
            return MAX_ON_STRETCH_SEC * 1000
        if not self.is_on and time.ticks_diff(now, self.off_at) >= MIN_BREAK_MS:
            return MAX_ON_STRETCH_SEC * 1000
        return MAX_ON_STRETCH_SEC * 1000 - time.ticks_diff(now, self.stretch_start)


relay = Relay(RELAY_PIN)

lamp_deadline = None  # ticks_ms at which "lamp on" expires; None when not in lamp mode
pattern = None  # dict(on_ms, off_ms, cycles, on, until) while a pattern runs


def start_pattern(on_ms, off_ms, cycles):
    global pattern
    pattern = {
        "on_ms": on_ms,
        "off_ms": off_ms,
        "cycles": cycles,
        "on": True,
        "until": time.ticks_add(time.ticks_ms(), on_ms),
    }
    relay.on()

def step_pattern():
    """Advance the running pattern at its deadline; switch off and reply when done."""
    global pattern
    if pattern is None:
        return
    now = time.ticks_ms()
    if time.ticks_diff(now, pattern["until"]) < 0:
        return
    if pattern["on"]:
        relay.off()
        pattern["on"] = False
        pattern["cycles"] -= 1
        if pattern["cycles"] <= 0:
            pattern = None
            print("pattern_done")
            print("pong")
            return
        # from the previous deadline, not from now: the loop notices a deadline up to
        # PATTERN_TICK_MS late, and over hundreds of phases that lateness would add up
        pattern["until"] = time.ticks_add(pattern["until"], pattern["off_ms"])
    else:
        relay.on()
        pattern["on"] = True
        pattern["until"] = time.ticks_add(pattern["until"], pattern["on_ms"])


def cancel_pattern():
    global pattern
    if pattern is None:
        return False
    pattern = None
    relay.off()
    return True

def tick_lamp_keepalive():
    """Switch the relay off when the "lamp on" keepalive has expired."""
    if lamp_deadline is not None and time.ticks_diff(time.ticks_ms(), lamp_deadline) > 0:
        lamp_off()
        print("[INFO] No keepalive from the host; lamp off")


def watchdog():
    """Whatever is running, switch the lamps off once a stretch reaches MAX_ON_STRETCH_SEC."""
    if relay.is_on and relay.stretch_left_ms() <= 0:
        cancel_pattern()
        lamp_off()
        print("lamp_limit")
        print("[INFO] Lamps on for MAX_ON_STRETCH_SEC; lamp off")


def heat(duration_sec):
    """Keep the relay on for duration_sec (cut at the stretch limit), and always switch
    it off afterwards. Blocking, so the limit is applied to the sleep itself."""
    left_ms = relay.stretch_left_ms()
    relay.on()
    try:
        time.sleep_ms(max(0, min(duration_sec * 1000, left_ms)))
    finally:
        relay.off()


def lamp_off():
    global lamp_deadline
    relay.off()
    lamp_deadline = None


def parse_ints(parts, count):
    try:
        return [int(part) for part in parts[:count]]
    except ValueError:
        return None


def longest_stretch_ms(on_ms, off_ms, cycles):
    """Longest continuous on-time of a pattern: short breaks do not count as breaks."""
    if off_ms < MIN_BREAK_MS:
        return on_ms * cycles + off_ms * (cycles - 1)
    return on_ms


def handle(line):
    global lamp_deadline
    parts = line.split()
    if not parts:
        return

    if parts[0] == "lamp":
        cancel_pattern()  # manual control cancels a running pattern
        if len(parts) == 2 and parts[1] == "on":
            if relay.stretch_left_ms() <= 0:
                lamp_off()
                print("error")  # the stretch limit is reached; leave them off for a while
                return
            relay.on()
            lamp_deadline = time.ticks_add(time.ticks_ms(), LAMP_KEEPALIVE_MS)
            print("lamp_on")
        elif len(parts) == 2 and parts[1] == "off":
            lamp_off()
            print("lamp_off")
        else:
            print("error")
        return

    if parts[0] == "pattern":
        if len(parts) == 2 and parts[1] == "stop":
            if cancel_pattern():
                print("pattern_stopped")
            else:
                print("error")
            return
        values = parse_ints(parts[1:], 3) if len(parts) == 4 else None
        if values is None:
            print("error")
            return
        on_ms, off_ms, cycles = values
        if on_ms < 10 or off_ms < 0 or cycles < 1:
            print("error")
            return
        if longest_stretch_ms(on_ms, off_ms, cycles) > MAX_ON_STRETCH_SEC * 1000:
            print("error")  # one stretch would exceed 5 min of continuous light
            return
        if on_ms * cycles > MAX_HEATING_SEC * 1000:
            print("error")
            return
        if (on_ms + off_ms) * cycles > MAX_PATTERN_SPAN_SEC * 1000:
            print("error")
            return
        if pattern is not None:
            print("error")  # a pattern is already running
            return
        lamp_deadline = None
        start_pattern(on_ms, off_ms, cycles)
        print(f"[INFO] Pattern {on_ms}ms on, {off_ms}ms off, {cycles} cycles")
        return

    if parts[0] == "pulse":
        values = parse_ints(parts[1:], 1) if len(parts) == 2 else None
        if values is None or values[0] < 10 or values[0] > MAX_ON_STRETCH_SEC * 1000:
            print("error")
            return
        if pattern is not None:
            print("error")
            return
        lamp_deadline = None
        start_pattern(values[0], 0, 1)
        print(f"[INFO] Pulse {values[0]}ms")
        return

    if parts[0] != "ping":
        return  # ignore anything that is not a command (e.g. REPL noise)

    if len(parts) != 4:
        print("error")
        return
    values = parse_ints(parts[1:], 2)
    if values is None:
        print("error")
        return
    frame_index, duration_sec = values
    if not 0 < duration_sec <= MAX_ON_STRETCH_SEC:
        print("error")
        return
    lamp_deadline = None  # a heating pulse ends with the relay off
    print(f"[INFO] Heating at frame {frame_index} for {duration_sec}s")
    heat(duration_sec)
    print("pong")


def main():
    poller = select.poll()
    poller.register(sys.stdin, select.POLLIN)
    buf = ""
    print("[INFO] Relay controller ready")
    while True:
        if poller.poll(PATTERN_TICK_MS if pattern is not None else 50):
            ch = sys.stdin.read(1)
            if ch in ("\n", "\r"):
                if buf:
                    handle(buf.strip())
                buf = ""
            elif len(buf) < MAX_LINE:
                buf += ch
            else:
                buf = ""
        step_pattern()
        tick_lamp_keepalive()
        watchdog()


main()
