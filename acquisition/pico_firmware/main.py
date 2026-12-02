"""Pico firmware for the thermography setup: switches the halogen-lamp relay.

Listens on USB serial (stdin) for one command per line, sent by
acquisition/camera/thermography.cpp:

    ping <frame_index> <duration_sec> <duration_sec>

It turns the relay on for duration_sec, turns it off, then replies "pong".
Malformed commands get "error". frame_index is only logged. The duration
appears twice for compatibility with the host program; only the first one
is used.

    lamp on      relay on, reply "lamp_on"
    lamp off     relay off, reply "lamp_off"

Positioning the lamps and checking the setup (thermography --lamp-cont, and
--lamp-flash for 1 Hz flashes). "lamp on" is a keepalive: the host repeats it
often, and if no "lamp on" arrives for LAMP_KEEPALIVE_MS the relay switches off
by itself, so a crashed host or a pulled cable never leaves the lamps on.
"""

import select
import sys
import time

from machine import Pin

RELAY_PIN = 15  # GPIO15 drives the lamp relay

# Upper bound on a single heating pulse, so a typo on the host cannot leave
# the lamps on indefinitely. Raise it if an experiment needs longer pulses.
MAX_HEATING_SEC = 300

# "lamp on" keeps the relay on only this long unless it is repeated.
LAMP_KEEPALIVE_MS = 3000

MAX_LINE = 64  # longer input is noise; drop it

relay = Pin(RELAY_PIN, Pin.OUT)
relay.off()

lamp_deadline = None  # ticks_ms at which "lamp on" expires; None when not in lamp mode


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


def handle(line):
    global lamp_deadline
    parts = line.split()
    if not parts:
        return

    if parts[0] == "lamp":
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

    if parts[0] != "ping":
        return  # ignore anything that is not a command (e.g. REPL noise)

    if len(parts) != 4:
        print("error")
        return
    try:
        frame_index = int(parts[1])
        duration_sec = int(parts[2])
    except ValueError:
        print("error")
        return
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
        if poller.poll(50):
            ch = sys.stdin.read(1)
            if ch in ("\n", "\r"):
                if buf:
                    handle(buf.strip())
                buf = ""
            elif len(buf) < MAX_LINE:
                buf += ch
            else:
                buf = ""
        if lamp_deadline is not None and time.ticks_diff(time.ticks_ms(), lamp_deadline) > 0:
            lamp_off()
            print("[INFO] No keepalive from the host; lamp off")


main()
