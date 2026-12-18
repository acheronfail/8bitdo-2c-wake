"""Linux hidraw transport for the 2C receiver and its resident updater."""

import errno
import hashlib
import os
import select
import struct
import time
from contextlib import contextmanager
from pathlib import Path

from firmware import A, Z


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def log(*args):
    print(round(time.monotonic() - start, 3), *args, flush=True)


start = time.monotonic()
USB = Path("/sys/bus/usb/devices")


def receiver_ports():
    matches = []
    for path in USB.iterdir():
        if ":" in path.name:
            continue
        try:
            if attr(path / "idVendor") == "2dc8" and attr(path / "idProduct") in (
                "301c",
                "310a",
                "3208",
            ):
                matches.append(path)
        except FileNotFoundError:
            continue
    return sorted(matches)


def find_port(allowed):
    matches = receiver_ports()
    require(
        len(matches) == 1,
        "Connect exactly one receiver and disconnect any other 8BitDo updaters",
    )
    port = matches[0]
    require(
        attr(port / "idProduct") in allowed,
        "Turn off the controller and check receiver mode",
    )
    return port


def attr(p):
    return p.read_text().strip()


def locate(port, pid):
    try:
        if attr(port / "idVendor") != "2dc8" or attr(port / "idProduct") != pid:
            return
        paths = []
        for h in Path("/sys/class/hidraw").glob("hidraw*"):
            dev = (h / "device").resolve()
            if (
                dev.parent.name == port.name + ":1.0"
                and dev.name.startswith("0003:2DC8:" + pid.upper() + ".")
                and dev.parent.parent == port.resolve()
            ):
                node = Path("/dev") / h.name
                if os.access(node, os.R_OK | os.W_OK):
                    paths.append((node, dev))
        if len(paths) == 1:
            return paths[0]
    except FileNotFoundError:
        pass


@contextmanager
def channel(port, pid, limit=10, *, quiet=False):
    t = time.monotonic() + limit
    while time.monotonic() < t:
        item = locate(port, pid)
        if item:
            break
        time.sleep(0.08)
    else:
        if quiet:
            raise RuntimeError("Check hidraw permissions or reconnect the receiver")
        log(
            "USB state",
            [
                (
                    h.name,
                    (h / "device").resolve().name,
                    os.access("/dev/" + h.name, os.W_OK),
                )
                for h in Path("/sys/class/hidraw").glob("hidraw*")
                if "2DC8" in str((h / "device").resolve())
            ],
        )
        raise RuntimeError(f"No accessible hidraw device on {port.name} for {pid}")
    node, dev = item
    fd = os.open(node, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        require(locate(port, pid) == item, "re-enumerated")
        if not quiet:
            log(port.name, pid, dev.name, node)
        time.sleep(0.25)
        yield fd
    finally:
        os.close(fd)


def send(fd, data, transition=False):
    require(len(data) == 64, "length")
    try:
        require(os.write(fd, data) == 64, "short write")
    except OSError as e:
        if not transition or e.errno not in [errno.ENODEV, errno.ESHUTDOWN, errno.EIO]:
            raise


def receive(fd, accept, timeout=1.5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if not select.select([fd], [], [], max(0, end - time.monotonic()))[0]:
            break
        reply = os.read(fd, 256)
        require(reply, "disconnected")
        if accept(reply):
            return reply
    raise RuntimeError("missing valid reply")


def readapp(fd, a, n):
    msg = bytearray(64)
    msg[:3] = bytes([0x81, 5, 5])
    msg[6:8] = n.to_bytes(2, "little")
    msg[14:18] = a.to_bytes(4, "little")
    send(fd, msg)
    return receive(
        fd,
        lambda r: (
            len(r) >= 18 + n
            and r[:3] == bytes([2, 5, 0])
            and r[4] == 5
            and r[6:8] == msg[6:8]
            and r[14:18] == msg[14:18]
        ),
    )[18 : 18 + n]


def packet(cmd, a=0, n=0):
    require(cmd in (5, 7, 8), "unsupported boot command")
    return struct.pack("<BHHHHII", 5, cmd, 0, n, 0, n, a).ljust(64, b"\0")


def bootread(fd, a, n, ident=False):
    msg = packet(8 if ident else 5, a, n)
    send(fd, msg)

    def valid(r):
        return (
            len(r) >= 18 + n - (2 if ident else 0)
            and r[:3] == bytes([0, 5, 0])
            and r[4:6] == msg[1:3]
            and r[6:8] == (b"\x02\0" if ident else msg[5:7])
            and r[14:18] == msg[13:17]
        )

    return receive(fd, valid)[18 : 18 + (2 if ident else n)]


def readspan(fd, fn, a, n):
    return b"".join(fn(fd, i, min(46, a + n - i)) for i in range(a, a + n, 46))


def identity(fd, fn, source):
    checks = [
        (a, n, digest(source[a : a + n]))
        for a, n in [(0x1F000, 16), (0x1E000, 512), (0, 32), (0x12000, 36)]
    ]
    for a, n, expected in checks:
        require(
            digest(readspan(fd, fn, a, n)) == expected, "unexpected image at " + hex(a)
        )
    log("unit, calibration, boot sample and empty staging record verified")


def switch(fd):
    send(fd, bytes([0x81, 5, 0, 0x51, 0]).ljust(64, b"\0"), True)


def verifyboot(fd, source):
    require(bootread(fd, 0, 4, True) == bytes([0x1C, 0x30]), "not a receiver")
    log("updater confirmed receiver 301c")
    identity(fd, bootread, source)


def restart(fd):
    send(fd, packet(7), True)


def crc(data):
    value = 0xFFFF
    for x in data:
        value ^= x
        for _ in range(8):
            value = (value >> 1) ^ (0xA001 if value & 1 else 0)
    return value


def tx(fd, a, payload=None):
    if payload is None:
        require(a == A, "erase address")
        cmd, n, c, payload = 4, 0, 0, b""
    else:
        require(
            0 < len(payload) <= 46 and A <= a and a + len(payload) <= Z, "out of bank"
        )
        cmd, n, c = 3, len(payload), crc(payload)
    msg = (struct.pack("<BHHHHII", 5, cmd, 0, n, c, Z - A, a) + payload).ljust(
        64, b"\0"
    )
    send(fd, msg)
    receive(
        fd,
        lambda r: (
            len(r) >= 18
            and r[:3] == bytes([0, 5, 0])
            and r[4:6] == msg[1:3]
            and r[14:18] == msg[13:17]
        ),
        10 if cmd == 4 else 2,
    )


def program(fd, source, goal):
    require(
        len(source) == len(goal) == 131072
        and source[:A] == goal[:A]
        and source[Z:] == goal[Z:],
        "protected region",
    )
    require(
        goal[A : A + 46] == source[A : A + 46] and goal[A + 8 : A + 12] == b"KNLT",
        "header",
    )
    verifyboot(fd, source)
    current = readspan(fd, bootread, 0, 0x20000)
    require(current == source, "source does not match, stopped before erase")
    log("source exact, writing only bank A with header last")
    tx(fd, A)
    require(readspan(fd, bootread, A, 46) == b"\xff" * 46, "header erase failed")
    for a in range(A + 46, Z, 46):
        block = goal[a : min(Z, a + 46)]
        if block != b"\xff" * len(block):
            tx(fd, a, block)
    require(
        readspan(fd, bootread, A, Z - A) == b"\xff" * 46 + goal[A + 46 : Z],
        "body mismatch, header left blank",
    )
    log("body read back exactly, committing unchanged header")
    tx(fd, A, goal[A : A + 46])
    full = readspan(fd, bootread, 0, 0x20000)
    require(full == goal, "complete verification failed, staying in updater")
    log("verified entire flash including protected areas", digest(full))


def enter(port, source):
    with channel(port, "301c") as fd:
        identity(fd, readapp, source)
        require(readspan(fd, readapp, A, Z - A) == source[A:Z], "app differs")
        switch(fd)


def normal(port, goal):
    with channel(port, "301c", 14) as fd:
        identity(fd, readapp, goal)
        require(
            readspan(fd, readapp, A, Z - A) == goal[A:Z], "running application mismatch"
        )
        log("running bank verified")
