# Duet instruction set, v2

32-bit instructions, 256 per engine, exactly 2 clocks each unless the instruction waits.
`sw/duet/asm.py` is the only encoder. `sw/duet/engine.py` is the cycle-exact reference model.

**Roles.** 0 = A, 1 = B, 2 = monitor, 3 = relay. The *live* role starts as the configured role. It becomes monitor when an
engine loses arbitration or fails `match`, and `role` restores it. Only A and B can own anything; `-` means nobody.

**Relay.** Side X (register 1) faces A, side Y (register 7) faces B. `edge`, `choice` and `put` set the direction of
their pins from the owner. `drv` sets it only for a pin that has none. `load O fifo` takes one queued item per byte:
select 1 replaces the byte O is sending, anything else or an empty queue lets it pass. On a pin in the `stretch` mask, the
relay holds side X low after A's falling edge, and at `edge A pin 1 @n` releases side Y first and side X once Y is high.

**Time.** `@n` is measured in clocks since the last completed `edge` or `choice`. The timer sticks at 65,535.

| Op | Syntax | The owner | Everyone else |
|---|---|---|---|
| 1 | `edge O pin v [tmo] @n` | drives pin = v at time n | nothing |
| | | then all roles wait until the pin reads v, and restart their timer | |
| 2 | `choice O p v q [tmo] @n` | makes one of three edges | sees which edge happened |
| 3 | `put O:p [O2:q] @n` | drives the next data bit | releases the pin |
| 4 | `get O:p [O2:q] [arb] @n` | samples, and checks its own bit | samples |
| 5 | `load O fifo [wait] [rev] [final] [check] [else=n]` or `load O imm=n [sel=s]` | takes the next byte | nothing |
| 6, 7 | `set n`, `loop L` | counted loop | same |
| 8 | `jif r0\|r1\|y mask value L` | jump if (r & mask) == value | same |
| 9 | `jmp L` | jump | same |
| 10 | `push r0\|r1\|imm=n [rev] tag=t` | report a byte to the host | same |
| 11 | `match O` | becomes a monitor if r0 differs from its address | nothing |
| 12 | `role`, `role B` | restores the configured role: everyone, or only engines configured as B | same |
| 13 | `drv O pin v` | drives at once, no waiting | nothing |
| 14 | `tick O p @n` | ends the bit at time n | same, or at the next edge on p (resynchronise) |
| 15 | `line init p [poly1]`, `line bad L`, `line eop L` | reset line state; jump on CRC or stuff error; jump on end of packet | same |
| 0 | `end` | halts | same |

- `choice` continues at pc+1 if p reached v, pc+2 if q rose, pc+3 if q fell, compared with the last `get`.
  The owner picks with the 2-bit select stored beside each FIFO byte.
- `get` shifts pin 1 into r0 and pin 2 into r1. A mismatch sets the lost flag. With `arb`, the engine also
  releases its pins, becomes a monitor and drops its unsent bytes.
- `tmo`: if the wait passes the engine's timeout, it releases its pins and restarts at address 0.

- `edge ... any` accepts somebody else's edge. `edge ... ready` drives only when there is something to send;
  an owner with nothing to send becomes the losing role and listens.
- `load ... check`: a queued byte with select 2 is replaced by the next CRC byte. `rev` does not reverse items with
  select 2 or 3. An empty queue with `final` gives select 1, with `final check` select 3.
- A CRC that starts at ones fills only its own width, taken from the polynomial's lowest term.

## Line-coded bits

`put O:p line [diff] [raw] [crc] [fold] [eop] @n` and `get O:p line [diff] [raw] [crc] [fold] [eop] [arb] @n` pass one bit
through NRZI, bit stuffing and CRC. All line state is computed from the sampled bus, so every role holds the same
values and knows when the next bit is a stuff bit. `loop L stuff` does not count stuff bits.

| Option | Meaning |
|---|---|
| `diff` | drive the next logical pin with the complement |
| `raw` | no stuffing |
| `crc` | the owner sends the next CRC bit |
| `fold` | include this bit in the CRC |
| `eop` | select 3 sends, and everyone recognises, both lines low |

A sender folds the bit it **meant** to send. If noise flips a bit, the sender's CRC and the listeners' CRCs differ.
A listener that sees an edge restarts its timer at the moment the edge arrived, even if it was busy at the time.

## Host port

SPI mode 0, SCK at most clk/10. Header `{write, space[2:0], addr[11:0]}`, then 32-bit words, MSB first.

| Space | Address | Meaning |
|---|---|---|
| 0 | `{engine, word}` | program memory (only while that engine is stopped) |
| 1 | `{engine, 0}` | role in bits 1:0, bit 2 = loser becomes B, bit 8 flushes the FIFOs |
| 1 | `{engine, 1}` | pin map, 4 bits for each of 4 logical pins |
| 1 | `{engine, 2}` | `{stretch mask, open-drain mask}`, 4 bits each. `stretch` marks the open-drain clock pin that side Y may hold low (relay only) |
| 1 | `{engine, 3}` | address mask and value |
| 1 | `{engine, 4}` | timeout, 0 = off |
| 1 | `{engine, 5}` | send a byte: `{select, data}` |
| 1 | `{engine, 6}` | read: `{valid, ..., tag, data}` |
| 1 | `{engine, 7}` | write: pin map of side Y; read: status `{reports waiting[21:18], bytes to send[17:14], overflow 13, timeout 12, lost 11, halted 10, live role[9:8], pc[7:0]}` |
| 1 | `{engine, 8}` | `{CRC starts at ones, invert CRC, NRZI, stuff on equal bits, stuff length[2:0]}` |
| 1 | `{engine, 9}`, `{engine, 10}` | polynomials 0 and 1, 16 bits, left aligned |
| 1 | `{engine, 11}` | expected CRC remainders `{poly 1, poly 0}`, 16 bits each |
| 2 | 0 / 1 / 2 | run mask / pins and bus-fight flag / chip ID |
