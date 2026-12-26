# Changelog

## Unreleased

### Added

- G-key sets: an app rule can choose what the G keys do in an application, or
  turn them off there. Sets are made on the G keys page.
- An app rule can leave the lighting unchanged and only choose the G keys.
- The transition for windows that no rule matches can be chosen. It was always
  a fade.
- **Pick a window** also shows the title of the window, to help write a rule
  that matches titles.

## 0.5.0 (2026-12-24)

### Added

- A setup window on the first run turns on the lighting service, checks the
  keyboard, and can allow or stop allowing typing effects and G keys to read
  key presses. **Set up…** on the Device page opens it again.
- The app has its own icon.

### Changed

- The on-screen keyboard looks like the real G915 X, and is shown on the
  G keys page too.
- G keys, App rules and Device moved to the sidebar, because they apply to
  every profile. Colors, Effects and Typing are the tabs of a profile.
- Click a G key on the picture or in the list to choose what it does.
- Settings are grouped into panels on every page.
- Duplicate, Rename and Delete are in a menu above the profile list.

## 0.4.0 (2026-12-23)

### Added

- App rules can match window titles, alone or together with an application.
  The lighting follows the title of the active window as it changes.
- App rules can be moved up and down. The first rule that matches wins.
- Profiles can be duplicated and dragged into order.
- A deleted profile can be brought back, with the rules, G keys and lock
  screen setting that used it.
- The effect at login has a Preview button.
- The Colors page says when a background effect covers the colors, and can
  turn it off.
- Arrow keys, Ctrl+A and Escape select keys on the on-screen keyboard.

### Changed

- A click selects only that key. Hold Ctrl or Shift to select more.
- A new profile starts from the default colors instead of copying the
  selected profile.
- Every field on the App rules page has a label.

### Fixed

- The effect at login played again whenever the keyboard was reconnected or
  the service restarted. It now plays once per login.
- An app rule or the fallback profile could cut off the effect at login.
- Deleting a profile left app rules, G keys and the lock screen pointing to
  it. The dialog now lists what else changes.
- G keys and app rules whose profile is missing say so, instead of showing
  another profile.

## Earlier versions

See the [commit history](https://github.com/joshman1019/g915x-rgb/commits/main).
