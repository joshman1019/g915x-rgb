"""``g915x-rgb-apply [name]``, the older name of ``g915x-rgbctl apply``."""

from __future__ import annotations

import sys

from . import ctl


def main() -> int:
    return ctl.main(["apply", "--", *sys.argv[1:]])


if __name__ == "__main__":
    sys.exit(main())
