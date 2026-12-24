# Duet

![gds](../../actions/workflows/gds.yaml/badge.svg) ![test](../../actions/workflows/test.yaml/badge.svg) ![proofs](../../actions/workflows/proofs.yaml/badge.svg) ![power](../../actions/workflows/power.yaml/badge.svg) ![docs](../../actions/workflows/docs.yaml/badge.svg)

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
talking. A Duet program already says so. **No protocol here has a relay program. It is the same program in another role.**

![One I2C read, seen on both sides of the relay. The sensor answers 18, the controller reads 64, and both sides see a correct transfer.](docs/relay.svg)

*One I2C read, from the simulation ([script](docs/make_figure.py)). Three engines, one program, three roles.*

> Status: laid out by GitHub Actions with no timing, routing, slew or LVS errors, and it passes Tiny Tapeout's precheck. The
> chip tests also pass on the gate-level netlist. Slow corner: 66 MHz. Nothing has been tested on hardware.

[**Live demo**](https://gregorydaley1209.github.io/duet-asic/demo/) (the engine in your browser) · [Write-up](docs/writeup.md) · [New protocols on finished hardware](docs/new-protocols.md) · [**Try your own protocol**](docs/try-it.md) · [Instruction set](docs/isa.md) · [Datasheet](docs/info.md) · [Host driver](sw/duet/host.py)

It is a tool for testing and debugging your own devices: see both sides of a bus, or give a controller a value that the real
sensor would rarely produce.

## Protocols the chip was designed around

| Program | Words | A / B / monitor | Relay | Read back by sigrok |
|---|---|---|---|---|
| [UART](sw/programs/uart.duet) | 29 | yes | yes | yes |
| [SPI modes 0, 2](sw/programs/spi.duet) and [1, 3](sw/programs/spi_cpha1.duet) | 26 each | yes | yes | yes |
| [I2C](sw/programs/i2c.duet), arbitration, repeated START, clock stretching (also through the relay) | 61 | yes | yes | yes |
| [CAN 2.0A](sw/programs/can.duet), arbitration, CRC, up to 1 Mbit/s | 70 | yes | pass only | yes |
| [SWD](sw/programs/swd.duet), hardware parity | 82 | yes | yes | yes |
| [USB low speed](sw/programs/usb_ls.duet), IN / OUT / SETUP transactions | 189 | yes | pass only | yes |

## Protocols it was not designed for

With the hardware finished, we [published a list](docs/new-protocols.md) of sixteen more protocols, and only then wrote
programs for them. The RTL and the assembler did not change for them. (One bug in the SPI host port was fixed later.)

- **15 of 16 work** as controller, target and monitor, read back by sigrok: JTAG, PS/2, 1-Wire, MDIO, LIN, DMX512, WS2812,
  NEC, RC-5, DALI, HDMI-CEC, Wiegand, Microwire, I2S and SWIM. Most programs have fewer than 60 words.
- **14 of 16 also work through the relay**, again without a line written for it.
- S/PDIF is too fast for the host port, and 1-Wire cannot pass a relay. The [list](docs/new-protocols.md) says why.

## Try your own

    cd test && pip install -r requirements.txt
    python3 try.py ../examples/handshake.duet -a "3c 81" -b "a5 7e"                  # every role, one made-up protocol
    python3 try.py ../examples/handshake.duet -a "3c 81" -b "a5 7e" --relay --change "0:0 1:42"
    python3 try.py ../examples/handshake.duet -a "3c 81" -b "a5 7e" --rtl             # loaded into the chip's RTL over SPI

Edit the file and run it again. [Five-minute guide](docs/try-it.md).

## Run the tests

    # in test/, with iverilog installed; sigrok-cli and yosys + z3 are optional
    PYTHONPATH=../sw python3 -m pytest test_relay.py test_roles.py test_more.py test_new.py test_demo.py   # every role, each chip on its own mismatched clock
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
