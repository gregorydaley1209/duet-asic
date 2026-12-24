/* Host port: SPI target, mode 0, sampled by clk (SCK at most clk/10).
 * Frame: 16-bit header {write, space[2:0], addr[11:0]}, then 32-bit words, MSB first, while CS is low.
 * The address increments per word, except in the register space (so FIFOs can burst).
 * SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module duet_host (input wire clk, rst_n, sck, mosi, cs_n, output reg miso,
  output reg wr, output reg rd, output reg rd_done, output reg seen, output reg [2:0] space, output reg [11:0] addr, output reg [31:0] wdata, input wire [31:0] rdata);
  reg [2:0] ck; reg [1:0] mo, cs;
  reg [4:0] n; reg hdr, w, bump; reg [30:0] sr; reg [31:0] osh; reg [1:0] ld;
  wire rise = ck[1] & ~ck[2], fall = ~ck[1] & ck[2];
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      ck<=0; mo<=0; cs<=2'b11; n<=0; hdr<=1; w<=0; bump<=0; sr<=0; osh<=0; ld<=0; miso<=0;
      wr<=0; rd<=0; rd_done<=0; seen<=0; space<=0; addr<=0; wdata<=0;
    end else begin
      ck<={ck[1:0],sck}; mo<={mo[0],mosi}; cs<={cs[0],cs_n};
      wr<=0; rd<=0; rd_done<=0; bump<=0; ld<={ld[0],rd};
      if (ld[1]) begin osh <= rdata; seen <= rdata[31]; end   // seen: the word being sent out holds a report
      if ((wr | bump) && space != 3'd1) addr <= addr + 12'd1;
      if (bump) rd <= 1'b1;                       // next word, after the address has moved
      if (cs[1]) begin n<=0; hdr<=1'b1; miso<=1'b0; end
      else begin
        if (rise) begin
          sr <= {sr[29:0], mo[1]}; n <= n + 5'd1;
          if (hdr && n == 5'd15) begin
            hdr<=1'b0; n<=0; w<=sr[14]; space<=sr[13:11]; addr<={sr[10:0],mo[1]}; rd<=~sr[14];
          end else if (!hdr && n == 5'd31) begin
            if (w) begin wr<=1'b1; wdata<={sr,mo[1]}; end
            else begin rd_done<=1'b1; bump<=1'b1; end
          end
        end
        if (fall && !hdr) begin miso<=osh[31]; osh<={osh[30:0],1'b0}; end   // quiet during the header
      end
    end
endmodule
`default_nettype wire
