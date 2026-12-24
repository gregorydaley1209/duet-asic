# Sixteen protocols the chip was not designed for

The hardware was designed around UART, SPI, I2C, CAN, SWD and low-speed USB. Its last change before this test was commit
`d0cbf29`. This list was committed after that (`fd6a019`), and before any program on it was written. The rule for the test:

1. The RTL and the assembler stay as they are. Only new files in `sw/programs/` are allowed.
2. Every protocol is tried in all four roles: A, B, monitor and relay.
3. sigrok's decoder for that protocol judges the wire. It is not our code.
4. What fails stays on the list, with the reason.

The first two are named in the competition post. The rest were picked by hand from sigrok's decoder list to cover different
kinds of wire: clocked and unclocked, one-way and shared, pulse widths, Manchester and biphase codes, and slow signals.

## Results

**15 of 16 work on one bus, as controller, target and monitor. 14 of 16 also work through a relay.** The RTL and the
assembler did not change for them. (Later we fixed one bug in the SPI host port, which no program depends on.) `test/test_new.py` holds the tests: random data, every chip on its own clock (up to 0.5% off),
sigrok reading both sides of the relay.

| | Protocol | Program | Words | A / B / monitor | Relay |
|---|---|---|---|---|---|
| 1 | JTAG | [jtag](../sw/programs/jtag.duet) | 15 | yes | yes, can change bits |
| 2 | PS/2, both directions, parity in hardware | [ps2](../sw/programs/ps2.duet) | 58 | yes | pass only (c) |
| 3 | 1-Wire: reset, presence, read and write | [onewire](../sw/programs/onewire.duet) | 38 | yes | **no** (a) |
| 4 | MDIO clause 22, read and write | [mdio](../sw/programs/mdio.duet) | 72 | yes | yes, can change bytes |
| 5 | LIN | [lin](../sw/programs/lin.duet) | 69 | yes | yes, can change bytes |
| 6 | DMX512 | [dmx512](../sw/programs/dmx512.duet) | 27 | yes | yes, can change bytes |
| 7 | WS2812 | [ws2812](../sw/programs/ws2812.duet) | 11 | yes | pass only (b) |
| 8 | NEC infrared | [nec](../sw/programs/nec.duet) | 27 | yes | pass only (b) |
| 9 | RC-5 infrared | [rc5](../sw/programs/rc5.duet) | 26 | yes | pass only (b) |
| 10 | DALI, command and answer | [dali](../sw/programs/dali.duet) | 46 | yes | pass only (b) |
| 11 | HDMI-CEC, with acknowledge | [cec](../sw/programs/cec.duet) | 40 | yes | pass only (b) |
| 12 | Wiegand | [wiegand](../sw/programs/wiegand.duet) | 13 | yes | pass only (b) |
| 13 | Microwire, read and write | [microwire](../sw/programs/microwire.duet) | 42 | yes | yes, can change bytes |
| 14 | I2S, 16-bit stereo | [i2s](../sw/programs/i2s.duet) | 51 | yes | yes, can change bytes |
| 15 | SWIM, read and write, parity in hardware | [swim](../sw/programs/swim.duet) | 197 | yes | pass only (b) |
| 16 | S/PDIF | none | | **no** (d) | **no** (d) |

**What failed, and why**

- (a) In a 1-Wire read slot both sides hold the wire low at once. A relay needs one owner per moment. It passes the low both
  ways, and the wire stays low forever.
- (b) The bit is the length of a pulse or the place of an edge. The replacement mechanism works on sampled levels, so it
  leaves a malformed pulse. The relay passes these protocols but cannot change them.
- (c) PS/2 has no frame start that everybody can count from, so queued changes do not line up with bytes.
- (d) Arithmetic, not an attempt: 48 kHz stereo needs 96,000 32-bit subframes a second. At 8 bits per queue item, that is
  12 Mbit/s over a host port that carries 6 Mbit/s at most.

**What the chip had to be told in roundabout ways**

- Manchester codes have no instruction. The host queues each bit as two levels, which costs two queue bits per bit.
- When both sides must hold a wire at once (CEC, 1-Wire), the program uses two logical pins mapped to the same real pin.
- Reports are sometimes raw: DALI bits arrive inverted, and a 1-Wire byte's first bit can arrive in the tag.
- The JTAG program carries clocks. The state machine of a JTAG target is the host's job.

**Limits of the test**

- The slow protocols (Wiegand, NEC, RC-5, DALI, CEC, PS/2, 1-Wire) are simulated on a 1 or 4 MHz chip clock to save time.
  The program is the same, only the constant for clocks per microsecond differs. A test checks that all constants also fit
  the 16-bit timer at 60 MHz.
- LIN runs at 600 kbit/s in the test instead of 19.2 kbit/s, for the same reason.
- These tests use the reference model, which matches the RTL clock for clock (`test/test_engine.py`). MDIO and WS2812 also
  run on the whole chip through its pins, on two pairs of engines at once.
- sigrok's SWIM decoder crashes at start-up in the packaged version. The test gives it a starting value for the sample rate
  in a temporary copy. Its decoding is unchanged.
