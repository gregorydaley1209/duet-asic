/* A monitor never drives, whatever the program and pins do. Proved by induction from reset, for all time.
 * SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module quiet (input wire clk, input wire [31:0] ir, input wire [3:0] px, py, input wire [9:0] txd, input wire txv, rxf, run);
  (* anyconst *) wire [3:0] od, str; (* anyconst *) wire [7:0] mval, mmask; (* anyconst *) wire [6:0] lcfg; (* anyconst *) wire [15:0] poly0; (* anyconst *) wire [15:0] poly1, res0, res1, tmo;
  reg rst_n = 0; always @(posedge clk) rst_n <= 1;
  wire [3:0] ox, oy; wire [1:0] live;
  duet_engine e (.clk(clk), .rst_n(rst_n), .run(run), .role(2'd2), .od(od), .stretch(str), .mval(mval), .mmask(mmask), .tmo(tmo), .lose_b(1'b0), .lcfg(lcfg),
    .poly0(poly0), .poly1(poly1), .res0(res0), .res1(res1), .pc(), .ir(ir), .pinsx(px), .pinsy(py), .dx(), .ox(ox), .dy(), .oy(oy),
    .tx_data(txd), .tx_valid(txv), .tx_pop(), .tx_flush(), .rx_data(), .rx_push(), .rx_full(rxf), .live(live), .halted(), .lost(), .timeout(), .ovf(),
    .f_rm(), .f_d(), .f_shared(), .f_check(), .f_v(), .f_done(), .f_sender());
  reg started = 0; always @(posedge clk) if (rst_n && !run) started <= 1;      // the role is taken while stopped
  always @(posedge clk) if (started) begin
    assert (live == 2'd2);
    assert (ox == 4'd0 && oy == 4'd0);
  end
endmodule
