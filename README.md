# G915 X RGB Controller

A Linux application for controlling per-key RGB lighting on the **Logitech G915 X** mechanical keyboard, connected by USB cable.

Only the wired model (USB ID `046d:c359`) is supported. The wireless G915 X LIGHTSPEED is a different device and has not been tried. If you have one, please open an issue with the output of `g915x-rgbctl devices`.

The US (ANSI) layout is tested. The European (ISO) layout can be chosen on the **Device** page, but has not been tried on such a keyboard.

No existing Linux tool (OpenRGB, g810-led, libratbag) supports the G915 X. This project communicates directly with the keyboard via HID++ 4.2 protocol over hidraw, providing full per-key color control.

## Features

- Per-key and group colors, with blends, recent colors, undo and redo
- 18 background effects, any of which can also play once at login
- Up to four more effects in layers, on all keys or some of them
- CPU load, memory use and CPU temperature shown as bars
- Optional typing effects: Glow, Ripple, Starburst and Heat
- Profiles you can start from ready-made looks, duplicate, reorder, export, import and bring back after deleting
- Profiles that switch with the active application or window title, with a fallback profile (KDE Plasma, Hyprland and Sway)
- Profiles and brightness that change at set times of the day
- G keys that switch profiles, change the brightness, run commands, press shortcuts or type text, with different sets of actions per application (pressing and typing need KDE Plasma)
- A brightness for every profile, and colors for Caps Lock and Num Lock while they are on
- A tray icon and a command line tool
- Turns off or shows a chosen profile when the screen locks; can dim when idle
- A Kirigami interface that follows your Plasma theme

## Installing (Arch Linux)

```bash
git clone https://github.com/joshman1019/g915x-rgb.git
cd g915x-rgb/packaging
makepkg -si
```

Reconnect the keyboard, then open **G915 X Lighting** from the application
menu. The first time, a setup window turns on the lighting service, checks the
keyboard and offers the optional permission below. To open it again, choose
**Set up…** on the **Device** page.

Without the setup window, start the service with
`systemctl --user enable --now g915x-rgb.service`.

## Command line

```bash
g915x-rgbctl list                       # the profiles
g915x-rgbctl apply Ocean                # switch to one
g915x-rgbctl next                       # or previous
g915x-rgbctl brightness 40              # or +10, -10
g915x-rgbctl toggle                     # the lights; or on, off
g915x-rgbctl status --json              # for scripts
```

`g915x-rgbctl --help` lists everything.

## Permissions

The package lets the logged-in user reach only the keyboard's lighting
interface, which does not carry key presses. No group membership is needed.

Typing effects and the G keys do need key presses. To allow them, install
`python-evdev` and choose **Allow** in the setup window, knowing that it lets
every program you run read this keyboard, including passwords you type. The
same window can take the permission back.

**Allow** copies an optional device rule. To do it yourself:

```bash
sudo cp /usr/share/doc/g915x-rgb/70-g915x-typing.rules /etc/udev/rules.d/
```

Then reconnect the keyboard. Until then, the **Typing** and **G keys** pages
say that key presses can't be read.

## G keys

On the **G keys** page, each of G1–G9 can switch the lighting profile, press
keys, type text, run a command, change the brightness, or turn the lights on
and off.

- **Press keys:** choose it, then press the combination to record, such as
  `Ctrl+Shift+T`, or a sequence such as `Ctrl+K, Ctrl+C`.
- **Type text:** enter the text to type.
- **Run a command:** enter it as in a terminal, such as `konsole`. It keeps
  running if the lighting service stops.

Pressing keys and typing go through KDE Plasma's remote desktop portal. Plasma
asks once for permission to control the keyboard, when you first assign such
an action, and remembers the answer. If you decline, the page offers to ask
again.

Text is typed with your current keyboard layout, so characters that layout
can't type, such as emoji, are skipped. G keys do nothing while the screen is
locked.

To make the G keys do something else in one application, add a set at the top
of the G keys page, then choose it for that application on the **App rules**
page. A rule can also turn the G keys off, and can leave the lighting
unchanged. The **Default** set is used everywhere else.

A turned-off G key only has no action from this app. Applications and KDE
still receive the key.

G keys can also be used in KDE's shortcut settings, which need no permission to
read key presses. KDE shows them under its own names, such as "Tools" for G1.
G8 and G9 arrive as Microphone Mute and Touchpad Toggle, so KDE may already act
on them.

## Desktops

App rules follow the active window on KDE Plasma, Hyprland and Sway. Hyprland
and Sway have only been tested with simulated windows, so reports are welcome.
There, **Pick a window** takes the window you used before the app.

## Settings

Settings live in `~/.config/g915x-rgb/`:

| File                 | Holds                                                                 |
| -------------------- | --------------------------------------------------------------------- |
| `profiles/`          | One JSON file per profile                                             |
| `profile_order.json` | The order of the profiles                                             |
| `auto_switch.json`   | Application rules and the fallback profile                            |
| `gkeys.json`         | G-key actions, by set                                                 |
| `schedule.json`      | Changes at set times, and which were made                             |
| `config.json`        | Device options, recent colors, the last chosen profile, Plasma's G-key permission and whether setup is done |

## Logs

```bash
journalctl --user -u g915x-rgb -f
```

## How It Works

The G915 X communicates via Logitech's HID++ 4.2 protocol over a USB HID interface. This project:

1. Discovers the keyboard's hidraw device (interface 2, vendor-specific HID++)
2. Queries the **PerKeyBacklightV2** feature (HID++ feature `0x8081`)
3. Sets individual key colors using the feature's set/commit protocol
4. Handles the G915 X's quirks:
   - Standard keys use HID keycode - 3 addressing
   - Modifier keys, G-keys, media keys, and logo use Logitech-specific addresses
   - Each message waits for its reply, and a frame is committed once; unpaced writes stall the keyboard

### Key Address Map

| Key Group                      | Address Range     | Notes             |
| ------------------------------ | ----------------- | ----------------- |
| Standard keys (A-Z, 0-9, etc.) | `HID keycode - 3` | Standard offset   |
| Modifiers (Shift, Ctrl, Alt)   | `0x68-0x6F`       | Logitech-specific |
| G-keys (G1-G9)                 | `0xB4-0xBC`       | Logitech-specific |
| Media keys                     | `0x9B-0x9E`       | Logitech-specific |
| Logo                           | `0xD2`            | Logitech-specific |

## Contributing

Contributions welcome! Changes need to work on Linux with KDE Plasma, and the
tests must pass there:

```bash
sudo pacman -S python-pytest
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

GitHub runs the same tests on Arch Linux for every pull request.

The tests need PySide6, dbus-python, PyGObject and libxkbcommon, which the
package's dependencies provide. To try a change without installing it, stop
the installed service and run both parts from the checkout:

```bash
systemctl --user stop g915x-rgb.service
PYTHONPATH=src python -m g915x_rgb.daemon    # in one terminal
PYTHONPATH=src python -m g915x_rgb.app       # in another
```

Most wanted:

- **Additional keyboard support** - the HID++ protocol is similar across Logitech keyboards. Adapting for G915, G815, or other models should be straightforward.

## License

MIT License - see [LICENSE](LICENSE) for details.

## Acknowledgments

- Protocol research informed by [keyleds](https://github.com/keyleds/keyleds), [g810-led](https://github.com/MatMoul/g810-led), and the Logitech HID++ community
- Built with Kirigami and PySide6
