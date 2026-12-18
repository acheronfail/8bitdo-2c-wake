"""Build the Home-button wake patches for the tested 1.00 application."""

from struct import pack, unpack_from

from recovery import call, ensure, wd


# Small TC32 encoder for the instructions used here. No external compiler.
class Code:
    def __init__(self, im):
        self.i = im
        self.pc = 0xD040
        self.labels = {}
        self.fix = []

    def label(self, k):
        self.labels[k] = self.pc

    def emit(self, w):
        ensure(
            0 <= w <= 65535
            and self.pc < 0xE000
            and self.i[self.pc : self.pc + 2] == b"\xff" * 2,
            "code overflow",
        )
        self.i[self.pc : self.pc + 2] = pack("<H", w)
        self.pc += 2

    def mov(self, r, n):
        self.emit(0xA000 + r * 256 + n)

    def cmp(self, r, n):
        self.emit(0xA800 + r * 256 + n)

    def ld(self, r, a, k=0):
        self.emit(0x4800 + k * 64 + a * 8 + r)

    def st(self, r, a, k=0):
        self.emit(0x4000 + k * 64 + a * 8 + r)

    def lw(self, r, a, k=0):
        self.emit(0x5800 + k * 64 + a * 8 + r)

    def sw(self, r, a, k=0):
        self.emit(0x5000 + k * 64 + a * 8 + r)

    def lit(self, r, x):
        self.fix.append((self.pc, "lit", r, x))
        self.emit(0x800 + r * 256)

    def j(self, where, cond="al"):
        self.fix.append((self.pc, cond, 0, where))
        self.emit(
            {
                "eq": 0xC000,
                "ne": 0xC100,
                "lo": 0xC300,
                "hi": 0xC800,
                "ls": 0xC900,
                "al": 0x8000,
            }[cond]
        )

    def bl(self, to):
        dest = self.labels[to] if isinstance(to, str) else to
        for w in unpack_from("<HH", call(self.pc, dest)):
            self.emit(w)

    def finish(self):
        if self.pc % 4:
            self.emit(0x46C0)
        pool = {}
        for pc, kind, r, val in self.fix:
            if kind == "lit":
                if val not in pool:
                    pool[val] = self.pc
                    self.emit(val & 65535)
                    self.emit(val >> 16)
                n = (pool[val] - ((pc + 4) & ~3)) // 4
                ensure(0 <= n < 256, "pool")
            else:
                n = (self.labels[val] - pc - 4) // 2
                span = 1024 if kind == "al" else 128
                ensure(-span <= n < span, "branch range")
                n &= 2 * span - 1
            self.i[pc : pc + 2] = pack("<H", unpack_from("<H", self.i, pc)[0] | n)


# Free SRAM beyond the stock BSS at 0x843104. No retention required.
S = 0x843200
# +0 status word, +2 previous Guide, +3 phase, +4 pending mode, +5 fresh
# press, +6 mode grace, +7 resume count, +8 start tick, +12 last resume.
IRQ = 0x800648
REQ = 0x842DF4
TICK = 0x800740


# V3 only: +16 is a latch, set after continuous USB suspend and cleared on
# resume. The latched state survives the 32-bit tick wrapping every 268 s.
QUIET = 16
QUIET_TICKS = 300 * 16000


def make(stock, *, auto_off=False):
    im = bytearray(wd(stock))
    p = Code(im)

    def hook(addr, original, name):
        pc = addr - 0x6000 if addr < 0x8300 else addr
        ensure(im[addr : addr + 4] == call(pc, original), f"hook {addr:x}")
        im[addr : addr + 4] = call(pc, p.pc)
        p.label(name)

    def ret():
        p.emit(0x0770)

    def push():
        p.emit(0x6500)

    def pop():
        p.emit(0x6D00)

    def suspend(no):
        p.lit(1, IRQ)
        p.lw(1, 1)
        p.mov(2, 8)
        p.emit(0x0211)
        p.j(no, "eq")  # tst r1,r2

    def init():
        p.lit(1, S)
        p.mov(2, 0)
        p.sw(2, 1)
        p.sw(2, 1, 1)
        p.sw(2, 1, 2)
        p.sw(2, 1, 3)
        if auto_off:
            p.st(2, 1, QUIET)

    for a in (0xB590, 0xB5D0, 0xB7B0):
        ensure(im[a : a + 2] == b"\x09\x02" and im[a + 7] == 128, "descriptor")
        im[a + 7] = 160
    hook(0x883E, 0x9924, "init")
    push()
    init()
    p.bl(0x9924)
    pop()
    hook(0x63B8, 0xA8F8, "reset")
    push()
    p.lit(1, S)
    p.mov(2, 0)
    p.st(2, 1)
    p.st(2, 1, 5)
    if auto_off:
        p.st(2, 1, QUIET)
        p.st(2, 1, 3)
    p.bl(0xA8F8)
    pop()
    # SETUP phase only. The stock caller has cleared its error flag.
    hook(0x87D4, 0x8648, "setup")
    p.lit(1, REQ)
    p.lw(2, 1)
    # A read-only 8-byte diagnostic request, no access to external addresses.
    p.lit(3, 0x5DC0)
    p.emit(0x029A)
    p.j("diag", "eq")
    p.lit(3, 0x00010300)
    p.emit(0x029A)  # cmp r2,r3
    p.j("enable", "eq")
    p.lit(3, 0x00010100)
    p.emit(0x029A)
    p.j("disable", "eq")
    p.ld(2, 1)
    p.cmp(2, 0)
    p.j("stock", "ne")
    p.ld(2, 1, 1)
    p.cmp(2, 9)
    p.j("stock", "ne")
    p.lit(2, S)
    p.mov(3, 0)
    p.st(3, 2)
    p.label("stock")
    push()
    p.bl(0x8648)
    pop()
    p.label("enable")
    p.mov(3, 2)
    p.j("feature")
    p.label("disable")
    p.mov(3, 0)
    p.label("feature")
    p.lw(2, 1, 1)
    p.cmp(2, 0)
    p.j("stock", "ne")
    p.lit(1, S)
    p.st(3, 1)
    p.mov(2, 0)
    p.st(2, 1, 5)
    p.lit(1, 0x800100)
    p.st(2, 1)
    ret()
    p.label("diag")
    p.lw(2, 1, 1)
    p.lit(3, 0x80000)
    p.emit(0x029A)
    p.j("stock", "ne")
    push()
    p.lit(1, S)
    p.lit(2, 0x842DF0)
    p.sw(1, 2)
    p.mov(3, 8)
    p.lit(2, 0x842DEA)
    p.emit(0x2013)
    p.mov(3, 0)
    p.lit(2, 0x800100)
    p.st(3, 2)
    p.bl(0x8418)
    pop()
    hook(0x873A, 0xA7EC, "status")
    p.mov(3, 2)
    p.emit(0x2003)
    p.lit(0, S)
    ret()
    # A suspended bus retains its currently enumerated mode. Only the last
    # requested selector runs after the bus resumes and settles.
    for a, fn, mode in [(0x6926, 0xAA78, 1), (0x6962, 0xAA60, 2), (0x696A, 0xAAE4, 3)]:
        tag = "mode" + str(mode)
        hook(a, fn, tag)
        p.lit(3, S)
        p.ld(1, 3, 3)
        p.cmp(1, 0)
        p.j(tag + "later", "ne")
        p.ld(1, 3, 6)
        p.cmp(1, 0)
        p.j(tag + "later", "ne")
        suspend(tag + "now")
        p.label(tag + "later")
        if auto_off and mode == 2:
            # The stock link monitor reports idle after a gap in packets.
            # A new controller startup may already have Home held.
            p.ld(1, 3, QUIET)
            p.cmp(1, 1)
            p.j("keep_edge", "ne")
            p.mov(1, 0)
            p.st(1, 3, 2)
            p.label("keep_edge")
        p.mov(1, mode)
        p.st(1, 3, 4)
        ret()
        p.label(tag + "now")
        if mode == 2:
            p.mov(1, 0)
            p.st(1, 3, 2)
        push()
        p.bl(fn)
        pop()
    hook(0x83AE, 0xD6C, "poll")
    p.emit(0x6530)  # save r4,r5,lr
    p.lit(4, S)
    p.lit(5, TICK)
    p.lw(5, 5)
    suspend("awake")
    p.ld(0, 4, 3)
    p.cmp(0, 0)
    if auto_off:
        p.j("begin_suspend", "eq")
        p.cmp(0, 1)
        p.j("sample", "ne")
        p.lw(1, 4, 2)
        p.emit(0xEA69)  # sub r1,r5,r1
        p.lit(2, QUIET_TICKS)
        p.emit(0x0291)
        p.j("sample", "lo")
        p.st(0, 4, QUIET)
        p.j("sample")
        p.label("begin_suspend")
    else:
        p.j("sample", "ne")
    p.sw(5, 4, 2)
    p.mov(0, 1)
    p.st(0, 4, 3)
    p.j("sample")
    p.label("awake")
    p.ld(0, 4, 3)
    p.cmp(0, 0)
    p.j("grace", "eq")
    p.mov(0, 0)
    p.st(0, 4, 3)
    p.st(0, 4, 5)
    if auto_off:
        p.st(0, 4, QUIET)
    p.sw(5, 4, 3)
    p.mov(0, 1)
    p.st(0, 4, 6)
    p.label("grace")
    p.ld(0, 4, 6)
    p.cmp(0, 0)
    p.j("flush", "eq")
    p.lw(1, 4, 3)
    p.emit(0xEA69)  # sub r1,r5,r1
    p.lit(2, 32000000)
    p.emit(0x0291)
    p.j("sample", "lo")
    p.ld(3, 4)
    p.cmp(3, 0)
    p.j("released", "eq")
    p.lit(2, 80000000)
    p.emit(0x0291)
    p.j("sample", "lo")
    p.label("released")
    p.mov(0, 0)
    p.st(0, 4, 6)
    p.label("flush")
    p.ld(0, 4, 4)
    p.cmp(0, 0)
    p.j("sample", "eq")
    p.mov(1, 0)
    p.st(1, 4, 4)
    p.cmp(0, 1)
    p.j("x", "eq")
    p.cmp(0, 3)
    p.j("d", "eq")
    p.st(1, 4, 2)
    p.bl(0xAA60)
    p.j("sample")
    p.label("x")
    p.bl(0xAA78)
    p.j("sample")
    p.label("d")
    p.bl(0xAAE4)
    p.label("sample")
    # The radio interrupt marks a valid packet ready before stock processing.
    p.lit(1, 0x842E39)
    p.ld(1, 1)
    p.cmp(1, 1)
    p.j("check", "ne")
    p.lit(1, 0x843004)
    p.ld(2, 1)
    p.cmp(2, 0x8D)
    p.j("check", "lo")
    p.cmp(2, 0x90)
    p.j("check", "hi")
    p.ld(1, 1, 5)
    p.mov(2, 2)
    p.emit(0x0011)  # and r1,r2
    p.ld(3, 4, 2)
    p.st(1, 4, 2)
    p.cmp(1, 0)
    p.j("check", "eq")
    p.cmp(3, 0)
    p.j("check", "ne")
    p.ld(0, 4, 3)
    p.cmp(0, 1)
    p.j("check", "ne")
    p.st(0, 4, 5)
    p.label("check")
    for offset, value in [(0, 2), (3, 1), (5, 1)]:
        p.ld(0, 4, offset)
        p.cmp(0, value)
        p.j("done", "ne")
    p.lw(1, 4, 2)
    p.emit(0xEA69)
    p.lit(2, 160000)
    p.emit(0x0291)
    p.j("done", "lo")
    suspend("done")
    p.ld(0, 4, 7)
    p.emit(0xB001)
    p.st(0, 4, 7)
    p.mov(0, 2)
    p.st(0, 4, 3)
    p.mov(0, 0)
    p.st(0, 4, 5)
    if auto_off:
        p.st(0, 4, QUIET)
    # Signal resume for 3 ms using the original 16 MHz system tick delay.
    p.lit(4, 0x80006E)
    p.ld(5, 4)
    p.mov(1, 64)
    p.emit(0x0329)
    p.st(1, 4)
    p.lit(0, 3000)
    p.bl(0x778)
    p.st(5, 4)
    p.label("done")
    p.bl(0xD6C)
    p.emit(0x6D30)
    if auto_off:
        # Only the checksum-validated input path calls this site. Pairing
        # replies use a different call. Leave the ready flag and payload for
        # the main loop even when rearming RX without a transmission.
        hook(0x6C36, 0x9E8, "reply")
        push()
        p.lit(3, S)
        p.ld(0, 3, QUIET)
        p.cmp(0, 1)
        p.j("ack", "ne")
        # Answer the first fresh Home report immediately when wake is armed.
        # Only poll can signal the host, with its usual USB feature checks.
        p.ld(0, 3)
        p.cmp(0, 2)
        p.j("listen", "ne")
        p.ld(0, 3, 2)
        p.cmp(0, 0)
        p.j("listen", "ne")
        p.lit(1, 0x843009)
        p.ld(1, 1)
        p.mov(2, 2)
        p.emit(0x0211)  # tst r1,r2
        p.j("listen", "eq")
        p.label("ack")
        p.bl(0x9E8)
        pop()
        p.label("listen")
        p.bl(0xAD0)
        pop()
    p.finish()
    return bytes(im), p.labels, p.pc
