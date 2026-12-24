# Duet

**A protocol chip where one program is the controller, the target, the monitor, and the box in the middle.**

Entry for the [Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/),
by Gregory Daley ([@gregorydaley1209](https://github.com/gregorydaley1209), gregorydaley1209@gmail.com).
IHP CMOS5L through Tiny Tapeout, 8x4 tiles, 60 MHz target.

A Duet instruction says what happens on a wire and **who owns it**. Load the same program into an engine and pick a role:

| Role | What the engine does |
|---|---|
| A | performs what A owns (I2C controller, USB host, debug probe) and waits for the rest |
| B | performs what B owns (I2C target, USB device, debug target) |
| Monitor | drives nothing and reports everything. Proved: no program can make it drive |
| **Relay** | sits between an A and a B, passes every bit in the right direction, and can replace bytes on the way |

The relay is the point of the design. A box spliced into a two-way wire has to know, for every bit, which side is
talking. A Duet program already says so. **No protocol here has a relay program. They all have a relay role.**

> Status: laid out by GitHub Actions with no timing, routing or LVS errors, and it passes Tiny Tapeout's precheck. The
> chip tests also pass on the gate-level netlist. Slow corner: 66 MHz. Nothing has been tested on hardware.

[Write-up](docs/writeup.md) · [Interactive demo](demo/) (open `demo/index.html` in a browser) · [Instruction set](docs/isa.md) · [Datasheet](docs/info.md)

## Protocols

| Program | Words | A / B / monitor | Relay | Read back by sigrok |
|---|---|---|---|---|
| [UART](sw/programs/uart.duet) | 29 | yes | yes | yes |
| [SPI modes 0, 2](sw/programs/spi.duet) and [1, 3](sw/programs/spi_cpha1.duet) | 26 each | yes | yes | yes |
| [I2C](sw/programs/i2c.duet), arbitration, repeated START, clock stretching (also through the relay) | 61 | yes | yes | yes |
| [CAN 2.0A](sw/programs/can.duet), arbitration, CRC, up to 1 Mbit/s | 70 | yes | pass only | yes |
| [SWD](sw/programs/swd.duet), hardware parity | 81 | yes | yes | yes |
| [USB low speed](sw/programs/usb_ls.duet), IN / OUT / SETUP transactions | 189 | yes | pass only | yes |

## Run it

    cd test && pip install -r requirements.txt        # also needs iverilog; sigrok-cli and yosys + z3 are optional
    PYTHONPATH=../sw python3 -m pytest test_relay.py test_roles.py test_more.py test_demo.py   # every role, each chip on its own mismatched clock
    make                                              # the whole chip through its pins
    make -f Makefile.engine                           # RTL against the reference model, every register, every clock
    python3 mutate.py                                 # plant bugs in the RTL; every one must be caught
    ../formal/run.sh && python3 ../formal/mutate.py   # proofs, and a check that the proofs can fail

## Credit

[Janus](https://github.com/duydat291007/Janus) and [RelWire](https://github.com/lblommesteyn/relwire), two other entries,
independently use one program for every role, and both were public before this one. See
[related work](docs/writeup.md#related-work). The SRAM power step (`odb_stripes.py`, `librelane_plugin_sram_pdn.py`,
`src/pdn_cfg.tcl`) comes from Tiny Tapeout's CMOS5L SRAM example, based on Ken Pettit's work. The SRAM simulation models
are IHP's. All are Apache-2.0.

## AI use

Claude (Anthropic) proposed the architecture and wrote the RTL, model, programs, tests, proofs and documents, directed by
Gregory Daley. What that means for checking the work is in the [write-up](docs/writeup.md#how-it-was-checked).
