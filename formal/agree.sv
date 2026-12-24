/* Agreement: two engines with different roles, same program word, same sampled pins, same shared state.
 * Unbounded one-step proof: `shared state equal` is preserved by every completed instruction, for every
 * 32-bit instruction word and every register value, given the premises listed below. Clocks may differ
 * between chips, so the statement is about completed instructions, not clock edges.
 * SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module agree (input wire clk);
  (* anyconst *) wire [31:0] ir; (* anyconst *) wire [3:0] pins; (* anyconst *) wire [1:0] ra, rb;
  (* anyconst *) wire [3:0] od, str; (* anyconst *) wire [7:0] mval, mmask; (* anyconst *) wire [6:0] lcfg; (* anyconst *) wire [15:0] poly0;
  (* anyconst *) wire [15:0] poly1, res0, res1; (* anyconst *) wire [9:0] txa, txb;
  (* anyconst *) wire tva, tvb;
  reg [1:0] n = 0; always @(posedge clk) if (n != 2'd3) n <= n + 2'd1;
  wire [80:0] sa, sb; wire [16:0] ca, cb; wire va, vb, na, nb, wa, wb, qa, qb, ha, hb; wire [3:0] da, db;
`define E(I,R,D,H,TX,TV,S,C,V,N,W,Q) duet_engine I (.clk(clk), .rst_n(1'b1), .run(1'b1), .role(R), .od(od), .stretch(str), .mval(mval), .mmask(mmask), .tmo(16'd0), \
    .lose_b(1'b0), .lcfg(lcfg), .poly0(poly0), .poly1(poly1), .res0(res0), .res1(res1), .pc(), .ir(ir), .pinsx(pins), .pinsy(pins), .dx(), .ox(), .dy(), .oy(), .f_d(D), .f_rm(Q), \
    .tx_data(TX), .tx_valid(TV), .tx_pop(), .tx_flush(), .rx_data(), .rx_push(), .rx_full(1'b0), .live(), .halted(H), .lost(), .timeout(), .ovf(), \
    .f_shared(S), .f_check(C), .f_v(V), .f_done(N), .f_sender(W));
  `E(a, ra, da, ha, txa, tva, sa, ca, va, na, wa, qa)
  `E(b, rb, db, hb, txb, tvb, sb, cb, vb, nb, wb, qb)

  // Premise for the CRC part: a sender's own bit reached the wire. When it did not, the CRCs differ on purpose.
  wire [1:0] pa = ir[24:23];
  wire ok = !(wa && da[pa] != pins[pa]) && !(wb && db[pa] != pins[pa]) && !qa && !qb;  // and no relay is replacing it

  reg okq;
  always @(posedge clk) begin
    okq <= ok;
    if (n == 0) begin
      assume (sa == sb && ca == cb && !ha && !hb && va && vb && ra != rb);
      assume (na && nb);                            // both roles have completed this instruction
    end
    if (n == 1) begin
      assert (sa == sb);                            // same path, same sampled data, same line state
      if (okq) assert (ca == cb);                   // same CRC and error verdict
    end
  end
`ifdef COVER
  always @(posedge clk) if (n == 1) cover (okq && sa[80:73] != 0);
`endif
endmodule
