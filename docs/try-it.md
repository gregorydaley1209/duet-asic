# Try a new protocol in five minutes

No RTL change, no hardware. You need Python 3, and Icarus Verilog for the last step.

    git clone https://github.com/gregorydaley1209/duet-asic && cd duet-asic/test
    pip install -r requirements.txt

**1. Run the example.** [`examples/handshake.duet`](../examples/handshake.duet) is a protocol we made up: three wires, a full
handshake for every bit, one byte in each direction. It has 26 words.

    python3 try.py ../examples/handshake.duet -a "3c 81" -b "a5 7e"

Role A sends 3c, role B answers a5, and so on. A, B and the monitor all run the same program, and each prints what it saw:

    A       0:3c 1:a5 0:81 1:7e
    B       0:3c 1:a5 0:81 1:7e
    monitor 0:3c 1:a5 0:81 1:7e

**2. Put a relay in the middle.** Same program, one more role. `--change` lets the first byte pass and replaces the second:

    python3 try.py ../examples/handshake.duet -a "3c 81" -b "a5 7e" --relay --change "0:0 1:42"

B still answers a5. A receives 42.

**3. Change it.** Some ideas, from easy to harder:

- Make it faster or slower: `--set T=20`.
- Send the low bit first: write `load A fifo wait rev` and `push r0 rev tag=0`.
- Let B refuse: after the byte, B owns one more bit, and `jif` branches on it. All roles take the same branch, because all of
  them sampled the bit.

The [instruction set](isa.md) is one page. `--words` prints the machine code.

**4. Load it into the chip.** `--rtl` does the same on the RTL of the whole chip. The program goes through the SPI port into
the SRAM, engines are configured, queues are served, and the pins are recorded:

    python3 try.py ../examples/handshake.duet -a "3c 81" -b "a5 7e" --rtl

It uses [`sw/duet/host.py`](../sw/duet/host.py), the driver for the real chip. [`sw/demo_board.py`](../sw/demo_board.py) shows the same steps on
the Tiny Tapeout demo board.

**5. Try the real ones.** Every program in [`sw/programs`](../sw/programs) runs the same way. Each file starts with what to queue:

    python3 try.py ../sw/programs/i2c.duet -a "a4 12 2:ff a5 ff" -b "de" --match a4 --mask fe
    python3 try.py ../sw/programs/ws2812.duet -a "12 ff 5a"
    python3 try.py ../sw/programs/swd.duet -a "a5" -b "1 11 22 33 44"

Waves are written to `try.vcd`. sigrok can read them: `sigrok-cli -I vcd -i try.vcd -P i2c:scl=scl:sda=sda`.
