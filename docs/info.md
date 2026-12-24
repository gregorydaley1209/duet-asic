## How it works

Duet is a programmable protocol emulator. Each instruction names an action on a wire and **who owns it**, so one program
is the controller, the target, the bus monitor, or a relay that sits between the two and can change bytes on the way.

- Four engines, each with a 256-word program memory (SRAM), an 8-entry queue in each direction, and 4 logical pins that
  can be mapped to any chip pin.
- Every instruction takes two clocks unless it waits. Times are counted in clocks from the last edge seen on the bus.
- CRC up to 16 bits, bit stuffing, NRZI and clock recovery are hardware.
- Programs exist for UART, SPI, I2C, CAN, SWD, low-speed USB, JTAG, MDIO, PS/2, 1-Wire, LIN, DMX512, I2S, Microwire,
  WS2812, DALI, HDMI-CEC, SWIM, Wiegand, NEC and RC-5.

The full instruction set and register map are in `docs/isa.md` in the repository.

### Host port

SPI mode 0 on `HOST_SCK`, `HOST_MOSI`, `HOST_CS_N`, `HOST_MISO`, at most one tenth of the chip clock. A frame is a 16-bit
header `{write, space[2:0], address[11:0]}` followed by 32-bit words, most significant bit first.

| Space | Contents |
|---|---|
| 0 | program memory: address = engine x 256 + word |
| 1 | engine registers: address = engine x 16 + register |
| 2 | 0 = run mask, 1 = pin levels and bus-fight flag, 2 = chip ID, 0x44554531 |

`IRQ` is high while any engine has a report waiting or has stopped, timed out, overflowed or lost arbitration.

## How to test

Clock: 60 MHz. Other clocks work if the programs' timing constants are changed to match. Memory is lost when the
project is deselected, so load programs after selecting it.

1. Hold `HOST_CS_N` high and reset the chip.
2. Read space 2, address 2. The answer must be `0x44554531`.
3. Load a program, a role and a pin map for each engine, queue some bytes, and set the run mask.

`sw/duet/host.py` does this from Python or MicroPython, and `sw/demo_board.py` is a complete example for the demo board:
the chip is an I2C controller, a sensor and a bus monitor at once, on `P0` (SDA) and `P1` (SCL). All three engines must
report the same bytes. No other parts are needed except two pull-up resistors.

## Pins

| Chip pins | Number in the pin map | Use |
|---|---|---|
| `uio[0]` to `uio[7]` | 0 to 7 | protocol pins, both directions, push-pull or open drain |
| `ui[3]` to `ui[7]` | 8 to 12 | protocol inputs |
| `uo[2]` to `uo[7]` | 8 to 13 | protocol outputs |
| none | 14, 15 | wires inside the chip, between engines |

Unconnected `uio` pins float. A protocol with an idle-high wire needs a pull-up.

## External hardware

- I2C, PS/2, 1-Wire, LIN, SWIM and HDMI-CEC need pull-up resistors, and level shifters where the bus is not 3.3 V.
- CAN, LIN, DMX512 and DALI need their usual line drivers.
- Low-speed USB needs the usual 1.5 kOhm pull-up on D-. It has not been tested for USB compliance.
