"""Back up, build, install or restore Ultimate 2C Wireless receiver firmware."""

import argparse
import os
import sys
from pathlib import Path

import transport as usb
from firmware import SIZE, build, validate


def save(path, data):
    # Never overwrite an existing backup or follow a symlink.
    with os.fdopen(
        os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
    ) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    usb.require(path.read_bytes() == data, "Disk verification failed")
    print("Saved", path, "SHA-256", usb.digest(data))


def backup(path):
    port = usb.find_port({"301c"})
    with usb.channel(port, "301c") as fd:
        first = usb.readspan(fd, usb.readapp, 0, SIZE)
        usb.require(
            usb.readapp(fd, SIZE - 8, 16) == first[-8:] + first[:8],
            "Unexpected flash boundary",
        )
        usb.require(
            usb.readspan(fd, usb.readapp, 0, SIZE) == first, "Backup reads disagree"
        )
    save(path, first)
    validate(first)
    print("Compatible stock firmware. Keep this backup with this receiver.")


def install(stock, restore):
    wake = build(stock)
    source, goal = (wake, stock) if restore else (stock, wake)
    port = usb.find_port({"301c", "3208"})
    if usb.attr(port / "idProduct") == "301c":
        usb.enter(port, source)
    with usb.channel(port, "3208") as fd:
        usb.program(fd, source, goal)
        usb.restart(fd)
    usb.normal(port, goal)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for name, description in [
        ("backup", "read the idle receiver twice into a new file"),
        ("build", "check a factory backup and create a .wake.bin image offline"),
        ("flash", "rebuild from a factory backup and install wake revision 2"),
        ("restore", "restore a matching receiver from wake revision 2 to stock"),
    ]:
        sub = actions.add_parser(name, help=description, description=description)
        sub.add_argument(
            "backup", type=Path, help="factory backup path for this receiver"
        )
        if name in ("flash", "restore"):
            sub.add_argument(
                "--write",
                action="store_true",
                required=True,
                help="allow erasing and rewriting the application bank",
            )
    args = parser.parse_args()
    if args.action == "backup":
        backup(args.backup)
        return
    stock = args.backup.read_bytes()
    if args.action == "build":
        save(args.backup.with_suffix(".wake.bin"), build(stock))
    else:
        install(stock, args.action == "restore")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, AssertionError) as exc:
        sys.exit(f"Stopped: {exc or type(exc).__name__}")
