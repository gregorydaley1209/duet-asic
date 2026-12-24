# Sixteen protocols the chip was not designed for

The hardware was designed around UART, SPI, I2C, CAN, SWD and low-speed USB. Its last change was commit `d0cbf29`. This
list was committed after that, and before any program on it was written. The rule for the test:

1. The RTL and the assembler stay as they are. Only new files in `sw/programs/` are allowed.
2. Every protocol is tried in all four roles: A, B, monitor and relay.
3. sigrok's decoder for that protocol judges the wire. It is not our code.
4. What fails stays on the list, with the reason.

The first two are named in the competition post. The rest were picked by hand from sigrok's decoder list to cover different
kinds of wire: clocked and unclocked, one-way and shared, pulse widths, Manchester and biphase codes, and slow signals.

| | Protocol | What is new about it |
|---|---|---|
| 1 | JTAG | four wires, state driven by a second data line |
| 2 | PS/2 | the *device* makes the clock, the host can interrupt it |
| 3 | 1-Wire | one shared wire, bits are pulse widths, presence pulse |
| 4 | MDIO | long frame, turnaround in the middle |
| 5 | LIN | break field, two talkers in one frame |
| 6 | DMX512 | break and mark timing, long frames |
| 7 | WS2812 | sub-microsecond pulse widths |
| 8 | NEC infrared | pulse distance, 9 ms leader |
| 9 | RC-5 infrared | Manchester, milliseconds per bit |
| 10 | DALI | Manchester, answer from the other side |
| 11 | HDMI-CEC | pulse widths on an open-drain wire, acknowledge bit inside a pulse |
| 12 | Wiegand | two data wires, no clock |
| 13 | Microwire | command and answer with different lengths |
| 14 | I2S | continuous clock, word select |
| 15 | SWIM | one wire, pulse widths, acknowledge both ways |
| 16 | S/PDIF | biphase mark, preambles that break the code |

Results: not started.
