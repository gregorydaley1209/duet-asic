## How it works

Duet is a programmable protocol emulator. Each instruction names an action on the wire and **who owns it**, so one
program is the controller, the target, the bus monitor, and a relay between the two. Four engines each have a 256-word program SRAM.
See `docs/isa.md`.

## How to test

Hold reset, then load a program, pin map and role for each engine over the SPI host port, and set the run mask.
`test/test.py` shows the full sequence for I2C, SPI and UART.

## External hardware

I2C needs pull-up resistors on the bus. Nothing else is required: engines can talk to each other on the chip.
