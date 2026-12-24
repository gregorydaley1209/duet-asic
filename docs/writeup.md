# Duet: who owns this bit?

## The idea

Most programmable I/O engines have instructions like "drive this pin" and "read this pin". A controller and a target
therefore need two programs, and a monitor needs a third. Duet's instructions describe the conversation instead:

    put  B:sda @Q          ; B owns this bit (the target's ACK)
    edge A scl 1 @2*Q      ; A raises the clock
    get  B:sda @1          ; everybody samples

The owner performs the action. Everybody else watches it happen. Three rules keep all roles in step:

1. **Edges are the clock.** Every role restarts its timer on the same observed edge.
2. **Branches use shared bits.** Programs branch on bits everybody sampled, so everybody takes the same path.
3. **Private choices are made visible.** With `choice`, the owner picks a path by which edge it makes: another data bit,
   STOP, or repeated START. The others learn the path from the edge.

## The relay

Splice a box into an I2C data wire. It must pass the controller's bits one way and the target's ACK the other way, on the
same wire, one bit apart. A plain repeater cannot tell who is talking. Interceptors usually solve this with a program
written for the job.

A Duet engine in the relay role runs the ordinary I2C program. Each instruction already names the owner of the bit, and
that is the direction. The relay has two pin maps, one per side, and forwards each pin from its owner's side.

The host can queue one item per byte: pass it, or replace it. In the tests, a target answers one value, the controller
receives another, and both see a correctly acknowledged transfer. With SWD, changing a byte also changes the parity bit.
The relay computes its CRC over the bits it sent, so it corrects the parity bit without being told.

**Slow targets.** An I2C target may hold the clock low to buy time. Through a plain repeater the controller would not
notice, because the relay learns of the hold only after it has let the clock rise. With the `stretch` mask set, the relay
holds the controller's clock low itself after every falling edge. When the program says the clock rises, it releases the
target's side first, waits until that side is really high, and only then lets the controller go. The program is
unchanged. It is tested with a target that holds the clock at random, up to ten bit times, while a byte is being replaced.

Limits:

- With `stretch` set, the relay times the low phase itself, so it must be loaded with the bus's bit time. Without it, the
  relay follows the controller at any speed.
- Do not replace bits that the program branches on: the two sides would take different paths.
- Bit-stuffed protocols (CAN, USB) can be passed but not altered, because replacing bits changes the number of stuff
  bits. CAN was tested with the talker on side X only.
- Each relay adds a few clocks of delay each way, so the bus must run slower. SWD works at a half period of 40 clocks. A
  tool that samples on the falling clock edge needed 80.

## The chip

Four engines, each with its own 256 x 32 SRAM, 8-entry queues and configuration. Every instruction costs exactly two
clocks unless it waits. Engines share nothing but the pins, so reloading one cannot disturb another: a test compares every
edge of a running UART with and without its neighbour being stopped, rewritten and restarted twice.

CRC, bit stuffing, NRZI and clock recovery are hardware, and all of their state is computed from the *sampled* bus. Every
role therefore holds the same values and knows when the next bit is a stuff bit.

**Layout.** The first attempt failed: the design was too dense to route on the three signal layers. The version here is
about a third smaller, from four logical pins per engine instead of eight, 16-bit CRCs instead of 32, and shorter queues.
It routes cleanly in 8x4 tiles at 45% utilisation:

| | |
|---|---|
| Speed, slow corner (1.08 V, 125 C) | 66 MHz, for a 60 MHz target. The slowest path starts at the SRAM |
| Setup, hold, routing, antenna and LVS errors | 0 |
| Slow signal edges | 3 SRAM inputs, up to 32% over the SRAM's limit in the slow corner |
| Tiny Tapeout precheck | passes |
| All chip tests on the netlist extracted from the layout flow, without wire delays | pass |
| Power, tool estimate at 1.2 V | 11 mW |

The tool's voltage-drop report does not run with this SRAM (see `src/config.json`). As a bound instead: a full-height
Metal4 stripe is 703 um long and 2.1 um wide, about 34 ohms, and there are at least 38 per supply. If the whole 9.5 mA
were drawn at the far end of stripes fed from one side only, the drop would be about 9 mV per supply. This is an average
figure. It does not cover current peaks at the clock edge.

## How it was checked

Claude, an AI model, wrote both the RTL and the model it is compared with. Agreement between the two is weak evidence, so
the important checks come from outside or attack the tests themselves.

| Check | What it can catch |
|---|---|
| sigrok reads the wires for all seven programs | a protocol understood wrongly |
| decoders written from the standards, sharing no code with the chip | wire errors, and what sigrok does not report |
| every chip on its own clock, up to 2% apart (5,000 ppm for USB, 2,000 for CAN) | timing that only works in lockstep |
| RTL against the model: every register, every clock, thousands of random programs | RTL errors |
| planted bugs, in the RTL and in the proofs | tests and proofs that cannot fail |

Two properties are proved with yosys and z3:

- **Agreement.** Take two engines with different roles, any instruction word, equal shared state, and the same sampled
  pins. When both finish the instruction, their shared state is still equal, including the next program address. The CRC
  part assumes the sender's bit reached the wire and no relay replaced it.
- **A monitor never drives**, whatever the program and pins do, for all time after its role is set.

Not proved: that two chips always sample the same value. That depends on clock tolerance and wiring. It is tested.

## Bugs worth telling

**The sender that agreed with the noise.** The sender computed its CRC from the bus, like everybody else. When noise
flipped a bit, the sender's CRC absorbed the error, and a damaged CAN frame was acknowledged as good. A sender now folds
in the bit it *meant* to send. Janus's author reports the same bug and the same fix. It seems to come with the idea.

**Everyone was wrong together.** The first SWD program passed every test between Duet engines. sigrok refused it. Real
targets change data after the rising clock edge, and ours changed it after the falling edge. All roles run the same
program, so they shared the mistake. Role symmetry hides exactly this kind of error, and only an outside judge finds it.

**The invisible impostor.** In a prototype we planted a bug that made the controller acknowledge itself. The waveform is
identical to a correct one, so no wire decoder can see it. It takes a check on *who* drives the wire.

**The edge that arrived while nobody was looking.** At 1 Mbit/s a listener noticed a resynchronising edge only when it
reached its next `get`, up to 14 clocks late. The hardware now records when the edge came, and a busy engine re-times to
that moment.

**Model and RTL disagreed about one default byte.** Random programs found that the RTL bit-reversed a default value in a
case where the model did not. On silicon, the USB device's default ACK would have been wrong.

## Related work

- **[Janus](https://github.com/duydat291007/Janus)** and **[RelWire](https://github.com/lblommesteyn/relwire)**, both
  entries in this competition, run one program for every role, with a role register or role mask. Duet was designed
  without knowledge of them, but both were public first, and Janus already has a finished layout and FPGA runs. The role
  idea is not claimed as new here.
- **[Chameleon](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC)**, another entry, sits in the middle of a live I2C
  bus and changes bytes under GDB, with a program written for that purpose. It handled clock stretching first, which is why ours now does too.
- **Ng, Shyamsunder, Pham, Sampson and Laeufer, "Specifying Hardware Communication as Programs"**
  ([arXiv 2606.13659](https://arxiv.org/abs/2606.13659)) describes a language where one protocol program is both the
  driver and the monitor in hardware testing.
- Multiparty session types and choreographies describe a conversation once and project it onto each participant.

What we have not found elsewhere is the relay as a *role*: an unmodified protocol program that becomes an in-line
interceptor because ownership gives the direction. We looked at about 27 public repositories on December 23, 2026.
Private and later entries may differ.

## Known limitations

- No FPGA run and no silicon. Pad delay is not modelled. Voltage drop is estimated by hand, not simulated.
- CAN: no active error frames. 29-bit frames are skipped, not received.
- USB: no bus reset, SOF, PRE or automatic data toggle. The host software supplies the PIDs.
- I2C: 7-bit addresses. A controller that loses arbitration drops its queue, and its host must queue it again.
- One relay replaces bytes for one side at a time.
- 10BASE-T is out of reach: a bit lasts 6 clocks, and an engine runs 3 instructions in that time.
