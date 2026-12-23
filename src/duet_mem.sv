/* 256 x 32 program memory: one IHP SRAM macro. Read data is valid one clock after the address.
 * SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module duet_mem (input wire clk, input wire en, we, input wire [7:0] addr, input wire [31:0] wdata, output wire [31:0] rdata);
  RM_IHPSG13_1P_256x32_c2_bm_bist sram (
    .A_CLK(clk), .A_MEN(en), .A_WEN(we), .A_REN(~we), .A_ADDR(addr), .A_DIN(wdata), .A_DLY(1'b1), .A_DOUT(rdata), .A_BM(32'hffffffff),
    .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0), .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0),
    .A_BIST_ADDR(8'h0), .A_BIST_DIN(32'h0), .A_BIST_BM(32'h0));
endmodule
`default_nettype wire
