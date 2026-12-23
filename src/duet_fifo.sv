/* SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module duet_fifo #(parameter W=10, parameter L=3) (
  input wire clk, rst_n, flush, push, pop, input wire [W-1:0] din, output wire [W-1:0] dout, output wire valid, full, output reg [L:0] level);
  reg [W-1:0] mem [0:(1<<L)-1];
  reg [L-1:0] rp, wp;
  assign dout = mem[rp]; assign valid = level != 0; assign full = level[L];
  wire pu = push & ~full, po = pop & valid;
  always @(posedge clk) if (pu) mem[wp] <= din;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin rp<=0; wp<=0; level<=0; end
    else if (flush) begin rp<=0; wp<=0; level<=0; end
    else begin
      if (pu) wp <= wp + 1'b1;
      if (po) rp <= rp + 1'b1;
      level <= level + {{L{1'b0}},pu} - {{L{1'b0}},po};
    end
endmodule
`default_nettype wire
