"""Duet on the Tiny Tapeout demo board (MicroPython, Tiny Tapeout SDK).

Not run on hardware yet: the chip does not exist. The driver it uses, duet/host.py, is tested against the RTL.

Copy to the board: this file, duet/host.py and i2c.json, made on a PC with
    cd sw && python3 -c "import json; from duet.asm import load; json.dump(load('i2c'), open('i2c.json', 'w'))"

The chip talks to itself: engine 0 is an I2C controller, engine 1 a temperature sensor at address 0x48, engine 2 listens.
Pins uio[0] (SDA) and uio[1] (SCL) need pull-up resistors, for example 4.7 kOhm to 3.3 V. A real sensor or a real
controller can join on the same two pins."""
import json
from duet.host import Duet


def bit_bang(tt):
    """SPI by hand on ui[0] (clock), ui[1] (data), ui[2] (select), uo[0] (answer). Slow, and good enough."""
    def level(sck, mosi, cs):
        tt.ui_in.value = 0xf8 | cs << 2 | mosi << 1 | sck

    def xfer(data):
        out = bytearray()
        level(0, 0, 0)
        for byte in data:
            v = 0
            for i in range(7, -1, -1):
                b = byte >> i & 1
                level(0, b, 0)
                level(1, b, 0)
                v = v << 1 | int(tt.uo_out.value) & 1
            out.append(v)
        level(0, 0, 0)
        level(0, 0, 1)
        return bytes(out)
    level(0, 0, 1)
    return xfer


def main():
    from ttboard.demoboard import DemoBoard
    tt = DemoBoard.get()
    tt.shuttle.tt_um_gdaley_duet.enable()
    tt.uio_oe_pico.value = 0
    xfer = bit_bang(tt)
    tt.clock_project_PWM(60_000_000)
    tt.reset_project(True)
    tt.reset_project(False)
    chip = Duet(xfer)
    chip.check()
    i2c = json.load(open('i2c.json'))
    chip.load(0, i2c, 'A', (0, 1))
    chip.load(1, i2c, 'B', (0, 1), match=0x48 << 1, mask=0xfe)
    chip.load(2, i2c, 'monitor', (0, 1))
    chip.send(1, 18)                       # the sensor says 18 degrees
    chip.send(0, 0x48 << 1 | 1, 255)       # read one byte
    chip.run(0, 1, 2)
    for e in 0, 1, 2:
        print('engine', e, chip.receive(e), chip.status(e))


if __name__ == '__main__':
    main()
