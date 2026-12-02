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

Safety: MAX_HEATING_SEC caps the total relay-on time of one command - a continuous
pulse and a whole pattern - so a typo on the host cannot keep the lamps lit for
long. Uploading this file restarts the board, and boot leaves the relay off.
"""

import select
import sys
import time

from machine import Pin

RELAY_PIN = 15  # GPIO15 drives the lamp relay

# Upper bound on the relay-on time of one command, continuous or pattern.
MAX_HEATING_SEC = 300

# Longest pattern the firmware accepts, from the first switch-on to the last.
MAX_PATTERN_SPAN_SEC = 900

# "lamp on" keeps the relay on only this long unless it is repeated.
LAMP_KEEPALIVE_MS = 3000

MAX_LINE = 64  # longer input is noise; drop it

PATTERN_TICK_MS = 20  # pattern timing quantum; the host's patterns are seconds-scale

relay = Pin(RELAY_PIN, Pin.OUT)
relay.off()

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
        pattern["until"] = time.ticks_add(now, pattern["off_ms"])
    else:
        relay.on()
        pattern["on"] = True
        pattern["until"] = time.ticks_add(now, pattern["on_ms"])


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


def heat(duration_sec):
    """Keep the relay on for duration_sec, and always switch it off afterwards."""
    relay.on()
    try:
        time.sleep(duration_sec)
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


def handle(line):
    global lamp_deadline
    parts = line.split()
    if not parts:
        return

    if parts[0] == "lamp":
        cancel_pattern()  # manual control cancels a running pattern
        if len(parts) == 2 and parts[1] == "on":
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
        if values is None or values[0] < 10 or values[0] > MAX_HEATING_SEC * 1000:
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
    if not 0 < duration_sec <= MAX_HEATING_SEC:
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


main()
