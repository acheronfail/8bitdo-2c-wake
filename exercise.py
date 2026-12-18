"""Execute the trial routines in a minimal TC32 interpreter with mocked stock calls."""

from struct import unpack_from

from wake import IRQ, QUIET, REQ, TICK, S


def check(image, labels):
    m = {}

    def put(a, n, size=1):
        for i, v in enumerate(n.to_bytes(size, "little")):
            m[a + i] = v

    def get(a, size=1):
        return int.from_bytes(bytes(m.get(a + i, 0) for i in range(size)), "little")

    seen = []

    def execute(name):
        pc = labels[name]
        r = [0] * 16
        r[0] = {"init": 254, "status": 0x842DEA}.get(name, 0)
        r[4:8] = [110, 111, 112, 113]
        stack = []

        def write(addr, value, size):
            assert S <= addr < S + (17 if "reply" in labels else 16) or addr in (
                0x842DEA,
                0x842DF0,
                0x80006E,
                0x800100,
            ), hex(addr)
            if addr == 0x80006E:
                seen.append(("resume", value))
            put(addr, value, size)

        z = c = False
        for _ in range(160):
            pos = pc
            ins, nxt = unpack_from("<HH", image, pos)
            pc += 2
            op = ins >> 11
            d = ins & 7
            s = (ins >> 3) & 7
            k = (ins >> 6) & 31
            reg = ins >> 8 & 7
            imm = ins & 255
            if op == 1:
                r[reg] = unpack_from("<I", image, ((pos + 4) & ~3) + imm * 4)[0]
            elif op in (4, 5, 8, 9, 10, 11):
                size = {2: 2, 4: 1, 5: 4}[op // 2]
                addr = r[s] + k * size
                if op & 1:
                    r[d] = get(addr, size)
                else:
                    write(addr, r[d], size)
            elif op == 22:
                r[reg] += imm
            elif op == 20:
                r[reg] = imm
            elif op == 21 or ins >> 6 == 10:
                a, b = (r[reg], imm) if op == 21 else (r[d], r[s])
                z = a == b
                c = a >= b
            elif ins >> 6 == 8:
                z = (r[d] & r[s]) == 0
            elif ins >> 6 == 0:
                r[d] &= r[s]
            elif ins >> 6 == 12:
                r[d] |= r[s]
            elif ins >> 9 == 0x75:
                r[d] = (r[s] - r[k & 7]) & 0xFFFFFFFF
            elif op == 16:
                pc = pos + 4 + 2 * ((ins & 1023) - (ins & 1024))
            elif ins >> 12 == 12:
                if {0: z, 1: not z, 3: not c, 8: c and not z, 9: not c or z}[
                    ins >> 8 & 15
                ]:
                    pc = pos + 4 + 2 * ((imm & 127) - (imm & 128))
            elif op == 18 and nxt >> 11 == 19:
                dest = pos + 4 + ((ins & 1023) - (ins & 1024)) * 4096 + (nxt & 2047) * 2
                pc += 2
                assert dest in [
                    0x9E8,
                    0xAD0,
                    0x8418,
                    0x9924,
                    0xA8F8,
                    0x8648,
                    0x778,
                    0xD6C,
                    0xAA60,
                    0xAA78,
                    0xAAE4,
                ], hex(dest)
                seen.append((dest, r[0]))
                if dest == 0x9924:
                    assert r[0] == 254
                if dest == 0x8648:
                    assert r[0] == 0
                if dest == 0x778:
                    assert r[0] == 3000
                r[:4] = [9, 8, 7, 6]
            elif ins >> 8 == 0x65:
                stack = [r[i] for i in range(8) if imm >> i & 1] + [r[14]]
            elif ins >> 8 == 0x6D:
                for i in range(8):
                    if imm >> i & 1:
                        r[i] = stack.pop(0)
                assert stack == [0]
                break
            elif ins == 0x0770:
                break
            else:
                raise ValueError(f"{ins:x} at {pos:x}")
        else:
            raise ValueError("no return")
        assert r[4:8] == [110, 111, 112, 113]
        return r[0]

    def setup(kind):
        put(REQ, kind, 8)
        execute("setup")

    def poll(ms, home=None, kind=0x8D):
        put(TICK, ms * 16000 & 0xFFFFFFFF, 4)
        put(0x842E39, int(home is not None))
        put(0x843004, kind)
        put(0x843009, 2 if home else 0)
        execute("poll")

    put(0x80006E, 31)
    for i in range(16):
        put(S + i, 255)
    execute("init")
    assert get(S, 16) == 0
    setup(0x8000000005DC0)
    assert get(0x842DF0, 4) == S and get(0x842DEA, 2) == 8 and seen[-1][0] == 0x8418
    for req in [0x00010300, 0x00010100]:
        for j in range(64):
            if j == 9:
                continue  # SET and CLEAR differ by exactly bit 9
            seen.clear()
            setup(req ^ (1 << j))
            assert seen and seen[0][0] == 0x8648, (hex(req), j, seen)
    for req, expect in [(0x10300, 2), (0x10100, 0), (0x10300, 2), (0x10900, 0)]:
        setup(req)
        ptr = execute("status")
        assert ptr == S and get(ptr, 2) == expect and get(0x842DEA, 2) == 2
    setup(0x10300)
    execute("reset")
    assert get(S, 2) == 0
    for armed in [0, 1]:
        for held in [0, 1]:
            for mode in [1, 2, 3]:
                for kind in (0x8D, 0x8E, 0x8F, 0x90, 0x92):
                    execute("init")
                    put(IRQ, 0, 4)
                    seen.clear()
                    execute("mode" + str(mode))
                    assert seen[0][0] == [0, 0xAA78, 0xAA60, 0xAAE4][mode]
                    poll(0, held)
                    if armed:
                        setup(0x10300)
                    put(IRQ, 8, 4)
                    seen.clear()
                    poll(268432)
                    execute("mode2")
                    execute("mode" + str(mode))
                    assert not [x for x in seen if x[0] != 0xD6C]
                    poll(268433, True, kind)
                    poll(268441, True, kind)
                    assert not [x for x in seen if x[0] == "resume"]
                    poll(268444, True, kind)
                    assert [x[1] for x in seen if x[0] == "resume"] == (
                        [95, 31] if armed and not held and kind != 0x92 else []
                    )
                    poll(268445, False, kind)
                    poll(268446, True, kind)
                    assert [x[1] for x in seen if x[0] == "resume"] == (
                        [95, 31] if armed and kind != 0x92 else []
                    )
                    assert not any(x[0] == "resume" for x in seen[:3])
                    put(IRQ, 0, 4)
                    seen.clear()
                    poll(268460)
                    poll(268690)
                    assert not [x for x in seen if x[0] != 0xD6C]
                    poll(268715)
                    assert all(x[0] == 0xD6C for x in seen)
                    if armed:
                        setup(0x10100)
                    poll(270500)
                    assert seen[-2][0] == [0, 0xAA78, 0xAA60, 0xAAE4][mode]
    execute("init")
    setup(0x10300)
    put(IRQ, 8, 4)
    seen.clear()
    poll(100)
    poll(120, False)
    execute("mode2")
    poll(230, False)
    assert all(x[0] == 0xD6C for x in seen)
    print(
        "Feature, status, reset, idle, 126 malformed/other requests and 60 suspend scenarios passed"
    )
    if "reply" not in labels:
        return

    def radio(home, expected):
        put(0x843009, 2 if home else 0)
        count = len(seen)
        execute("reply")
        assert len(seen) == count + 1 and seen[-1][0] == expected

    ack, listen = 0x9E8, 0xAD0
    for armed in [False, True]:
        for held in [False, True]:
            for start in (0, 268400):
                put(S + QUIET, 1)
                execute("init")
                if armed:
                    setup(0x10300)
                seen.clear()
                put(IRQ, 0, 4)
                radio(held, ack)
                poll(start, held)
                put(IRQ, 8, 4)
                poll(start)
                poll(start + 299, held)
                radio(held, ack)
                poll(start + 300, held)
                radio(held, listen)
                poll(start + 1000, held)
                # Crossing a complete 32-bit tick period cannot undo silence.
                poll(start + 268450)
                radio(held, listen)
                assert not [x for x in seen if x[0] == "resume"]
                execute("mode2")
                poll(start + 270000)
                radio(True, ack if armed else listen)
                poll(start + 270001, True)
                assert [v for k, v in seen if k == "resume"] == (
                    [95, 31] if armed else []
                )
                radio(False, ack if armed else listen)
                put(IRQ, 0, 4)
                poll(start + 270002)
                radio(False, ack)

    execute("init")
    setup(0x10300)
    put(IRQ, 8, 4)
    poll(0)
    poll(350)
    radio(False, listen)
    execute("reset")
    radio(False, ack)
    put(IRQ, 0, 4)
    poll(400)
    put(IRQ, 8, 4)
    poll(450)
    poll(550)
    put(IRQ, 0, 4)
    poll(560)
    radio(False, ack)
    print("V3 radio reply, Home, disconnect, timer wrap, reset and short suspend passed")
