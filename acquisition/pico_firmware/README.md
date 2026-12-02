# Pico relay firmware

MicroPython firmware for the Raspberry Pi Pico that switches the halogen-lamp relay during a thermography recording. The host program `acquisition/camera/thermography.cpp` sends it one command over USB serial when heating should start, or drives the lamps for positioning with `thermography --lamp-cont` / `--lamp-flash`.

The Pico used to drive a dual filter-wheel system as well. That hardware is gone, and the firmware is now relay-only. The old code is in git history: commit `2df92c9`.

## Wiring

| Pico pin | Connected to |
|---|---|
| GPIO15 | Relay input (lamps on when high) |

## Serial protocol

The Pico reads one line per command from USB serial (115200 baud) and replies on the same port.

```
ping <frame_index> <duration_sec> <duration_sec>
```

- Turns the relay on for `duration_sec` seconds, turns it off, then replies `pong`.
- `frame_index` is only logged.
- `duration_sec` appears twice because `thermography.cpp` sends it twice; only the first value is used.
- Durations must be between 1 and `MAX_ON_STRETCH_SEC` (300 s, set in `main.py`).
- A malformed or out-of-range command gets the reply `error`, and the relay is left off.
- Lines that don't start with `ping` or `lamp` are ignored.

Example session:

```
> ping 100 5 5
[INFO] Heating at frame 100 for 5s
pong          (after 5 s)
```

The reply only comes **after** heating has finished, so the host must wait at least `duration_sec` seconds before giving up.

```
lamp on
lamp off
```

- `lamp on` switches the relay on and replies `lamp_on`; `lamp off` switches it off and replies `lamp_off`. Anything else after `lamp` gets `error`.
- `lamp on` is a **keepalive**: if it isn't repeated within `LAMP_KEEPALIVE_MS` (3 s), the Pico switches the relay off by itself and prints `[INFO] No keepalive from the host; lamp off`. A crashed host program or a pulled cable can't leave the lamps on.
- `thermography --lamp-cont` sends `lamp on` every second until Ctrl+C or for 5 min at most, then `lamp off`.
- `thermography --lamp-flash` flashes the lamps at 1 Hz: `lamp on`, 200 ms, `lamp off`, 800 ms, until Ctrl+C or for 5 min at most. The short pulses heat the lamps and the sample much less, and every `lamp on` refreshes the keepalive deadline, so a host that dies leaves the relay off within 3 s.

## Lamp limits

The lamps are never on for more than 5 minutes at a stretch:

- `MAX_ON_STRETCH_SEC = 300`: the longest continuous on-time. Off phases shorter than `MIN_BREAK_MS` (5 s) don't break a stretch, so `pattern 200000 1000 2` counts as one 401 s stretch and is refused. `ping` and `pulse` longer than this get `error`.
- A watchdog on the relay itself enforces the same limit whatever combination of commands caused it (a pattern followed at once by `lamp on`, a keepalive held too long): it switches the relay off, cancels any pattern and prints `lamp_limit`. A `lamp on` sent then gets `error` until the lamps have been off for 5 s.
- `MAX_HEATING_SEC = 900`: total on-time of one command (a pattern of several stretches).
- `MAX_PATTERN_SPAN_SEC = 1800`: longest pattern from first switch-on to last.

`thermography` checks `--illum` against the same numbers before it opens the camera.

## Serial port

Address the board by its stable by-id path. The `/dev/ttyACM*` number depends on enumeration order: when the ODrive controller is connected it takes `ttyACM0`, and the Pico ends up on `ttyACM1`.

```bash
PICO_PORT=/dev/serial/by-id/usb-MicroPython_Board_in_FS_mode_e6614104034a962a-if00
```

The same path is the default in `acquisition/camera/picoserial.h`. Set the `PICO_SERIAL_PORT` environment variable to override it.

Opening the port normally raises DTR, and MicroPython reacts to that with a soft reset. `picoserial.h` avoids this by keeping DTR and RTS low. Keep that in mind if you write another host program.

## Uploading the firmware

`mpremote` is the only dependency in this folder's `pyproject.toml`:

```bash
cd acquisition/pico_firmware
uv sync
uv run mpremote connect "$PICO_PORT" fs cp main.py :main.py
uv run mpremote connect "$PICO_PORT" reset
```

To try the firmware by hand, open a REPL with `uv run mpremote connect "$PICO_PORT"` and type a command such as `ping 0 2 2`. The relay should click on for 2 s, then you should see `pong`. Exit with `Ctrl-]`.

Other ways to upload work too:
- **Thonny:** select the "MicroPython (Raspberry Pi Pico)" interpreter, then *Save as → Raspberry Pi Pico → `main.py`*.
- **USB mass storage:** hold BOOTSEL while plugging in the board. Note that this route needs the MicroPython UF2 to be installed first.

The VS Code MicroPico extension is configured through `.micropico` and `.vscode/`.

## Troubleshooting

- **No `pong`, or a timeout on the host:**
  - Check that nothing else holds the port open: a stray `mpremote`, a Thonny session, or a second host program.
  - Check that `main.py` was actually uploaded and the board was reset after the upload.
- **`error` reply:** the duration is out of range, or the command doesn't have exactly four fields.
- **`thermography --lamp-cont` / `--lamp-flash` says the Pico did not confirm `lamp on`:** the Pico runs firmware older than these options. Upload `main.py` again.
- **Relay doesn't click:** check the relay's supply and the GPIO15 wiring. Test it from the REPL with `from machine import Pin; Pin(15, Pin.OUT).on()`.
