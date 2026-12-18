"""Offline TC32 recovery trial. Only alters a copy in memory."""

from struct import pack, unpack_from


def ensure(cond, msg):
    if not cond:
        raise ValueError(msg)


def call(pc, dst):
    delta = dst - pc - 4
    ensure(not (delta & 1) and -0x400000 <= delta < 0x400000, "bad branch")
    return pack("<HH", 0x9000 | ((delta >> 12) & 2047), 0x9800 | ((delta >> 1) & 2047))


def wd(stock):
    out = bytearray(stock)
    ensure(
        out[0xABB8:0xABBE] == bytes.fromhex("0349 00ab f2c1"),
        "missing parameter validation",
    )
    # Only reached on report 81 05 00 51. The caller already saved LR.
    # Stock param=0 checks remain intact. Param=5a arms a watchdog trial.
    out[0xABB8:0xABBC] = call(0xABB8, 0xD000)
    code = (
        bytes.fromhex(
            "0349 5aab 01c0 00ab 7007"
        )  # ldrb r3,[r0,4], cmp, beq trial, cmp r3,0, bx lr
        + call(0xD00A, 0xB394)  # stock disable interrupts
        + bytes.fromhex("3ca0 5aa1")  # retained updater request
        + call(0xD012, 0x534)  # stock RAM analog_write
        + bytes.fromhex("fe87")
    )  # wait for the existing watchdog, no software reset
    ensure(out[0xD000:0xD018] == b"\xff" * len(code), "no space")
    out[0xD000:0xD018] = code
    return bytes(out)


def test(image):
    # Interpret each variant of the stock updater parameter after the command prefix.
    for param in range(256):
        pc = 0xABB8
        disabled = False
        flag = None
        r = [0] * 16
        for _ in range(22):
            w, v = unpack_from("<HH", image, pc)
            at = pc
            pc += 2
            if w >> 11 == 18 and v >> 11 == 19:
                displacement = ((w & 2047) << 12) + ((v & 2047) << 1)
                target = (
                    at
                    + 4
                    + (
                        displacement
                        if displacement < 4194304
                        else displacement - 8388608
                    )
                )
                r[14] = at + 4
                pc = at + 4
                if target == 0xB394:
                    disabled = True
                elif target == 0x534:
                    ensure(disabled and r[0] == 60, "unexpected register")
                    flag = r[1]
                else:
                    pc = target
            elif w == 0x4903:
                r[3] = param
            elif w >> 8 == 0xAB:
                z = r[3] == (w & 255)
            elif w >> 8 in (192, 193):
                if z == (w >> 8 == 192):
                    pc = at + 4 + 2 * unpack_from("b", image, at)[0]
            elif w == 0x0770:
                pc = r[14]
            elif w >> 11 == 20:
                r[w >> 8 & 7] = w & 255
            elif w == 0x87FE:
                pc = at
                break
            else:
                raise ValueError(hex(at))
            if pc in (0xABBE, 0xABA4):
                break
        if param == 90:
            ensure(pc == 0xD016 and flag == 90 and disabled, "no watchdog wait")
        else:
            ensure(
                pc == (0xABBE if param == 0 else 0xABA4)
                and flag is None
                and not disabled,
                "stock command changed",
            )
    print("256 updater parameter paths passed")
