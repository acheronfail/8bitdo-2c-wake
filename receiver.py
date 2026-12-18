"""Back up, build, install or restore Ultimate 2C Wireless receiver firmware."""

import argparse
import os
import sys
from pathlib import Path

import transport as usb
from firmware import SIZE, STOCK, WAKE, WAKE_V3, A, Z, build, validate


def status():
    """Identify each idle application without entering the updater or reading unit data."""
    ports = usb.receiver_ports()
    if not ports:
        print("No 8BitDo receivers found.")
        return

    print(f"{'Port':<10} {'Mode':<10} {'USB wake':<16} Firmware")
    failed = False
    for port in ports:
        mode, wake = "unknown", "unknown"
        try:
            pid = usb.attr(port / "idProduct")
            mode = {"301c": "idle", "310a": "gamepad", "3208": "updater"}.get(pid, "?")
            if not int(usb.attr(port / "bmAttributes"), 16) & 0x20:
                wake = "unsupported"
            else:
                try:
                    wake = usb.attr(port / "power/wakeup") or "capable"
                except FileNotFoundError:
                    wake = "capable"

            if pid == "301c":
                with usb.channel(port, pid, limit=1, quiet=True) as fd:
                    bank = usb.readspan(fd, usb.readapp, A, Z - A)
                signature = usb.digest(bank)
                firmware = {
                    STOCK: "Stock 1.00",
                    WAKE: "Wake v2 (1.00)",
                    WAKE_V3: "Wake v3 (1.00)",
                }.get(signature, f"Unknown (SHA-256 {signature[:12]}…)")
            elif pid == "310a":
                firmware = "Turn off the controller and retry"
            else:
                firmware = "Unchecked (requires idle mode)"
        except (OSError, RuntimeError, ValueError) as exc:
            failed = True
            firmware = f"Unreadable: {exc}"
        print(f"{port.name:<10} {mode:<10} {wake:<16} {firmware}", flush=True)
    if failed:
        raise SystemExit(1)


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


def images(stock, action):
    v2 = build(stock)
    if action == "flash":
        return stock, v2
    if action == "restore":
        return v2, stock
    usb.require(action in ("upgrade-v3", "rollback-v3"), "unknown transition")
    v3 = build(stock, auto_off=True)
    return (v2, v3) if action == "upgrade-v3" else (v3, v2)


def install(stock, action):
    source, goal = images(stock, action)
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
    actions.add_parser("status", help="show firmware and USB wake state for each receiver")
    for name, description in [
        ("backup", "read the idle receiver twice into a new file"),
        ("build", "check a factory backup and create a .wake.bin image offline"),
        ("build-v3", "build the experimental automatic shutdown image offline"),
        ("upgrade-v3", "upgrade a matching v2 receiver to v3"),
        ("rollback-v3", "return a matching v3 receiver to v2"),
        ("flash", "rebuild from a factory backup and install wake revision 2"),
        ("restore", "restore a matching receiver from wake revision 2 to stock"),
    ]:
        sub = actions.add_parser(name, help=description, description=description)
        sub.add_argument(
            "backup", type=Path, help="factory backup path for this receiver"
        )
        if name in ("flash", "restore", "upgrade-v3", "rollback-v3"):
            sub.add_argument(
                "--write",
                action="store_true",
                required=True,
                help="allow erasing and rewriting the application bank",
            )
    args = parser.parse_args()
    if args.action == "status":
        return status()
    if args.action == "backup":
        backup(args.backup)
        return
    stock = args.backup.read_bytes()
    if args.action == "build":
        save(args.backup.with_suffix(".wake.bin"), build(stock))
    elif args.action == "build-v3":
        save(args.backup.with_suffix(".wake-v3.bin"), build(stock, auto_off=True))
    else:
        install(stock, args.action)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, AssertionError) as exc:
        sys.exit(f"Stopped: {exc or type(exc).__name__}")
