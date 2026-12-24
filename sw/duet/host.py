"""Host driver. Needs one function, xfer(bytes) -> bytes, that sends one SPI frame (mode 0, chip select low throughout).
Runs under Python and MicroPython. `sw/demo_board.py` connects it to the Tiny Tapeout demo board.

    chip = Duet(xfer); chip.check()
    chip.load(0, i2c, 'A', pins=(0, 1))               # i2c = duet.asm.load('i2c'), or the same as JSON
    chip.load(1, i2c, 'B', pins=(0, 1), match=0x48 << 1, mask=0xfe)
    chip.send(1, 0x19); chip.send(0, 0x91, 0xff); chip.run(0, 1)
    chip.receive(0)                                   # [(tag, byte), ...]"""
ROLES = {'A': 0, 'B': 1, 'monitor': 2, 'relay': 3}
# Settings that belong to a protocol. Everything else needs none.
#   line = {CRC starts at ones, invert CRC, NRZI, stuff on equal bits, stuff length[2:0]}
SETTINGS = {
    'can': dict(line=0x0d, poly0=0x4599 << 1, loser_becomes_b=True),
    'swd': dict(poly0=0x8000),
    'swim': dict(poly0=0x8000),
    'ps2': dict(line=0x20, poly0=0x8000),
    'usb_ls': dict(line=0x76, poly0=5 << 11, poly1=0x8005, residue=0x800d << 16, timeout=720),
    'lin': dict(timeout=15 * 3125),
}


class Duet:
    def __init__(self, xfer):
        self.xfer, self.mask = xfer, 0

    def write(self, space, addr, *words):
        f = bytearray([0x80 | space << 4 | addr >> 8, addr & 255])
        for w in words:
            f += bytes([w >> 24 & 255, w >> 16 & 255, w >> 8 & 255, w & 255])
        self.xfer(bytes(f))

    def read(self, space, addr, n=1):
        r = self.xfer(bytes([space << 4 | addr >> 8, addr & 255] + [0] * (4 * n)))[2:]
        return [r[i] << 24 | r[i + 1] << 16 | r[i + 2] << 8 | r[i + 3] for i in range(0, 4 * n, 4)]

    def check(self):
        if self.read(2, 2)[0] != 0x44554531:
            raise OSError('no Duet chip: check reset, clock and SPI wiring')

    def run(self, *engines):
        """Starts engines. Engines that already run keep running."""
        for e in engines:
            self.mask |= 1 << e
        self.write(2, 0, self.mask)

    def stop(self, *engines):
        for e in engines:
            self.mask &= ~(1 << e)
        self.write(2, 0, self.mask)

    def load(self, engine, program, role, pins, other_side=None, match=0, mask=0, stretch=0, line=0, poly0=0, poly1=0,
             residue=0, timeout=0, loser_becomes_b=False):
        """Stops the engine, loads a program and configures it. `pins` and `other_side` (relay only) list the chip pin of
        each logical pin. `stretch` is a mask of logical pins."""
        self.stop(engine)
        self.write(0, engine << 8, *program['words'])
        nibbles = lambda p: sum(x << 4 * i for i, x in enumerate(p or ()))
        reg = [ROLES[role] | loser_becomes_b << 2 | 1 << 8, nibbles(pins), stretch << 4 | program['od'], mask << 8 | match, timeout]
        for i, v in enumerate(reg):
            self.write(1, engine << 4 | i, v)
        for i, v in ((7, nibbles(other_side)), (8, line), (9, poly0), (10, poly1), (11, residue)):
            self.write(1, engine << 4 | i, v)

    def send(self, engine, *items):
        """Queues items for the engine: a byte, or (select, byte). The queue holds eight."""
        self.write(1, engine << 4 | 5, *[i[0] << 8 | i[1] if isinstance(i, tuple) else i for i in items])

    def receive(self, engine):
        """Everything the engine has reported: [(tag, byte), ...]"""
        out = []
        while True:
            w = [x for x in self.read(1, engine << 4 | 6, 8) if x >> 31]
            out += [(x >> 8 & 7, x & 255) for x in w]
            if len(w) < 8:
                return out

    def status(self, engine):
        s = self.read(1, engine << 4 | 7)[0]
        return dict(pc=s & 255, live='AB--'[s >> 8 & 3], halted=s >> 10 & 1, lost=s >> 11 & 1, timeout=s >> 12 & 1,
                    overflow=s >> 13 & 1, to_send=s >> 14 & 15, received=s >> 18 & 15)

    def fight(self):
        """True if two engines have driven one pin to different levels since the last call."""
        f = self.read(2, 1)[0] >> 16 & 1
        self.write(2, 1, 0)
        return bool(f)
