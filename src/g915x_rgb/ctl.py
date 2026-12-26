"""Control the lighting from a terminal or a script: ``g915x-rgbctl``."""

from __future__ import annotations

import argparse
import glob
import json
import sys

import dbus

from .backend import PRODUCT_ID, VENDOR_ID
from .config import get_last_profile
from .profile import load_all_profiles
from .transitions import TRANSITIONS

BUS_NAME = "org.g915xrgb.Controller"


def _service() -> dbus.Interface:
    # D-Bus starts the service if it is not running.
    return dbus.Interface(
        dbus.SessionBus().get_object(BUS_NAME, "/org/g915xrgb/Controller"), BUS_NAME)


def _status() -> dict:
    return json.loads(_service().GetStatus())


def _set(option: str, value) -> None:
    if not _service().SetOption(option, json.dumps(value)):
        raise SystemExit("The service refused the change")


def _status_text(status: dict) -> str:
    options = status["options"]
    lines = [f"Keyboard:   {'connected' if status['connected'] else 'not connected'}",
             f"Profile:    {status['current_profile'] or 'none'}",
             f"Lights:     {'on' if options['lights_on'] else 'off'}",
             f"Brightness: {options['brightness']}%"]
    if status["battery_percent"] >= 0:
        lines.append(f"Battery:    {status['battery_percent']}%")
    return "\n".join(lines)


def show_status(args) -> None:
    status = _status()
    print(json.dumps(status, indent=2) if args.json else _status_text(status))


def list_profiles(_args) -> None:
    for profile in load_all_profiles():
        print(profile.name)


def apply(args) -> None:
    name = " ".join(args.profile) or get_last_profile() or "Default"
    service = _service()
    service.ReloadProfiles()
    if not service.SwitchProfile(name, args.transition):
        raise SystemExit(f"No profile named {name!r}")
    print(f"Applied {name}")


def step(args) -> None:
    if not _service().StepProfile(args.step):
        raise SystemExit("There are no profiles")
    print(f"Applied {_status()['current_profile']}")


def brightness(args) -> None:
    if args.level is not None:
        sign, digits = args.level[:1], args.level.lstrip("+-").rstrip("%")
        if not digits.isdecimal():
            raise SystemExit(f"Not a brightness: {args.level!r}")
        if sign in ("+", "-"):
            _service().StepBrightness(int(sign + digits))
        else:
            _set("brightness", max(5, min(100, int(digits))))
    print(f"{_status()['options']['brightness']}%")


def lights(args) -> None:
    on = not _status()["options"]["lights_on"] if args.on is None else args.on
    _set("lights_on", on)
    print("on" if on else "off")


def list_devices(_args) -> None:
    """What a request to support another keyboard should include."""
    found = set()                   # a device has several interfaces
    for path in glob.glob("/sys/class/hidraw/hidraw*/device/uevent"):
        with open(path) as f:
            info = dict(line.strip().split("=", 1) for line in f if "=" in line)
        bus, vendor, product = (int(part, 16) for part in info["HID_ID"].split(":"))
        if vendor == VENDOR_ID:
            supported = "supported" if product == PRODUCT_ID else "not supported"
            found.add(f"{vendor:04x}:{product:04x}  bus {bus}  {info.get('HID_NAME', '')}  ({supported})")
    print("\n".join(sorted(found)) or "No Logitech devices found")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="g915x-rgbctl", description="Control the lighting of a Logitech G915 X keyboard.")
    commands = p.add_subparsers(required=True, metavar="command")

    def add(name: str, function, text: str, **defaults) -> argparse.ArgumentParser:
        c = commands.add_parser(name, help=text, description=text)
        c.set_defaults(function=function, **defaults)
        return c

    add("status", show_status, "show the profile, brightness and connection").add_argument(
        "--json", action="store_true", help="show everything, for scripts")
    add("list", list_profiles, "list the profiles")
    c = add("apply", apply, "switch to a profile, or show the last one again")
    c.add_argument("profile", nargs="*", help="its name; the last one if left out")
    c.add_argument("--transition", choices=list(TRANSITIONS), default="", metavar="NAME",
                   help=f"one of {', '.join(TRANSITIONS)}")
    add("next", step, "switch to the next profile", step=1)
    add("previous", step, "switch to the previous profile", step=-1)
    add("brightness", brightness, "show or change the brightness").add_argument(
        "level", nargs="?", help="a percentage, or a change such as +10 or -10")
    add("devices", list_devices, "list the Logitech devices, to ask for support of one")
    add("on", lights, "turn the lights on", on=True)
    add("off", lights, "turn the lights off", on=False)
    add("toggle", lights, "turn the lights on or off", on=None)
    return p


def _arguments(argv: list[str]) -> list[str]:
    """Let ``brightness -10`` be a change and not an unknown option."""
    if len(argv) == 2 and argv[0] == "brightness" and argv[1][:1] == "-" and argv[1][1:2].isdigit():
        return [argv[0], "--", argv[1]]
    return argv


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(_arguments(sys.argv[1:] if argv is None else argv))
    try:
        args.function(args)
    except dbus.DBusException as e:
        print(f"Could not reach the lighting service: {e.get_dbus_message()}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
