/* Duet: a protocol emulator where one program is the controller, the target and the monitor.
 * Copyright (c) 2026 Gregory Daley
 * SPDX-License-Identifier: Apache-2.0
 *
 * Physical pins seen by engines:  read 0-7 uio, 8-12 ui[3:7], 13 constant 1, 14-15 internal wires
 *                                 write 0-7 uio, 8-13 uo[2:7], 14-15 internal wires (pulled up) */
`default_nettype none
module tt_um_gdaley_duet (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input wire [7:0] uio_in,
    output wire [7:0] uio_out, uio_oe, input wire ena, clk, rst_n);
  localparam N = 4;

  reg [1:0] rs; wire rstn = rs[1];
  always @(posedge clk or negedge rst_n) if (!rst_n) rs <= 0; else rs <= {rs[0],1'b1};

  // ---- host port -------------------------------------------------------------------------------
  wire miso, wr, rd, rd_done, seen; wire [2:0] space; wire [11:0] addr; wire [31:0] wdata; reg [31:0] rdata;
  duet_host host (.clk, .rst_n(rstn), .sck(ui_in[0]), .mosi(ui_in[1]), .cs_n(ui_in[2]), .miso, .wr, .rd, .rd_done, .seen, .space, .addr, .wdata, .rdata);
  wire [1:0] he = addr[5:4];
  wire reg_wr = wr && space == 3'd1;
  reg [N-1:0] run; reg fight;

  // ---- pins ------------------------------------------------------------------------------------
  reg [15:0] p1, p2, out_v, out_en;
  wire [15:0] raw = {out_v[15:14], 1'b1, ui_in[7:3], uio_in};
  wire [15:0] low [0:N-1], high [0:N-1];
  wire [15:0] any_low  = low[0]  | low[1]  | low[2]  | low[3];
  wire [15:0] any_high = high[0] | high[1] | high[2] | high[3];
  always @(posedge clk or negedge rstn)
    if (!rstn) begin p1<=16'hffff; p2<=16'hffff; out_v<=16'hffff; out_en<=0; fight<=0; end
    else begin
      p1 <= raw; p2 <= p1;
      out_v <= ~any_low; out_en <= any_low | any_high;
      if (|(any_low & any_high)) fight <= 1'b1;
      else if (wr && space == 3'd2 && addr[1:0] == 2'd1) fight <= 1'b0;
    end
  wire irq;
  assign uio_out = out_v[7:0]; assign uio_oe = out_en[7:0];
  assign uo_out  = {out_v[13:8], irq, miso};

  // ---- engines ---------------------------------------------------------------------------------
  wire [31:0] mem_q [0:N-1], st [0:N-1], rxw [0:N-1];
  wire [N-1:0] want, mem_en, mem_we; wire [7:0] mem_a [0:N-1];
  genvar e, l, p;
  generate for (e = 0; e < N; e = e + 1) begin : g
    reg [1:0] role; reg [15:0] map, mapy; reg [3:0] od, stretch; reg [7:0] mval, mmask; reg [15:0] tmo;
    reg lose_b; reg [6:0] lcfg; reg [15:0] poly0, poly1, res0, res1;
    wire sel = reg_wr && he == e;
    always @(posedge clk or negedge rstn)
      if (!rstn) begin role<=2'd2; map<=0; mapy<=0; od<=0; stretch<=0; mval<=0; mmask<=0; tmo<=0; lose_b<=0; lcfg<=0; poly0<=0; poly1<=0; res0<=0; res1<=0; end
      else if (sel) case (addr[3:0])
        4'd0: {lose_b, role} <= wdata[2:0];
        4'd1: map <= wdata[15:0];
        4'd2: {stretch, od} <= wdata[7:0];
        4'd3: {mmask, mval} <= wdata[15:0];
        4'd4: tmo <= wdata[15:0];
        4'd7: mapy <= wdata[15:0];
        4'd8: lcfg <= wdata[6:0];
        4'd9: poly0 <= wdata[15:0];
        4'd10: poly1 <= wdata[15:0];
        4'd11: {res1, res0} <= wdata;
        default: ;
      endcase

    wire [7:0] pc; wire [3:0] dx, ox, dy, oy, lpx, lpy; wire [1:0] live; wire halted, lost, timeout, ovf;
    wire [9:0] txd; wire txv, txf, tx_pop, tx_flush; wire [10:0] rxi, rxo; wire rxv, rxf, rx_push; wire [3:0] txl, rxl;
    wire mem_host = !run[e] && space == 3'd0 && addr[9:8] == e;
    assign mem_en[e] = run[e] || (mem_host && (wr || rd));
    assign mem_we[e] = !run[e] && wr;
    assign mem_a[e]  = run[e] ? pc : addr[7:0];
    duet_engine eng (.clk, .rst_n(rstn), .run(run[e]), .role, .od, .stretch, .mval, .mmask, .tmo, .lose_b, .lcfg, .poly0, .poly1, .res0, .res1, .pc, .ir(mem_q[e]), .pinsx(lpx), .pinsy(lpy), .dx, .ox, .dy, .oy,
      .tx_data(txd), .tx_valid(txv), .tx_pop, .tx_flush, .rx_data(rxi), .rx_push, .rx_full(rxf), .live, .halted, .lost, .timeout, .ovf);
    wire flush = sel && addr[3:0] == 4'd0 && wdata[8];
    duet_fifo #(.W(10), .L(3)) txq (.clk, .rst_n(rstn), .flush(flush | tx_flush), .push(sel && addr[3:0] == 4'd5), .pop(tx_pop), .din(wdata[9:0]), .dout(txd), .valid(txv), .full(txf), .level(txl));
    duet_fifo #(.W(11), .L(3)) rxq (.clk, .rst_n(rstn), .flush(flush), .push(rx_push), .pop(rd_done && seen && space == 3'd1 && he == e && addr[3:0] == 4'd6), .din(rxi), .dout(rxo), .valid(rxv), .full(rxf), .level(rxl));
    assign rxw[e] = rxv ? {1'b1, 20'd0, rxo} : 32'd0;
    assign st[e]  = {10'd0, rxl, txl, ovf, timeout, lost, halted, live, pc};
    assign want[e] = rxv | halted | timeout | ovf | lost;

    wire [7:0] lo [0:15], hi [0:15];
    for (l = 0; l < 4; l = l + 1) begin : lpin
      wire [3:0] m = map[4*l +: 4];
      wire [3:0] n = mapy[4*l +: 4];
      assign lpx[l] = p2[m]; assign lpy[l] = p2[n];
      for (p = 0; p < 16; p = p + 1) begin : x
        assign lo[p][l]   = ox[l] && !dx[l] && m == p;
        assign hi[p][l]   = ox[l] &&  dx[l] && m == p;
        assign lo[p][4+l] = oy[l] && !dy[l] && n == p;
        assign hi[p][4+l] = oy[l] &&  dy[l] && n == p;
      end
    end
    for (p = 0; p < 16; p = p + 1) begin : r
      assign low[e][p] = |lo[p]; assign high[e][p] = |hi[p];
    end
  end endgenerate
  // Memories sit outside the loop so the layout config can name them without brackets.
  duet_mem mem0 (.clk, .en(mem_en[0]), .we(mem_we[0]), .addr(mem_a[0]), .wdata, .rdata(mem_q[0]));
  duet_mem mem1 (.clk, .en(mem_en[1]), .we(mem_we[1]), .addr(mem_a[1]), .wdata, .rdata(mem_q[1]));
  duet_mem mem2 (.clk, .en(mem_en[2]), .we(mem_we[2]), .addr(mem_a[2]), .wdata, .rdata(mem_q[2]));
  duet_mem mem3 (.clk, .en(mem_en[3]), .we(mem_we[3]), .addr(mem_a[3]), .wdata, .rdata(mem_q[3]));
  assign irq = |want;

  always @(posedge clk or negedge rstn)
    if (!rstn) run <= 0; else if (wr && space == 3'd2 && addr[1:0] == 2'd0) run <= wdata[N-1:0];

  always @* begin
    rdata = 32'd0;
    case (space)
      3'd0: rdata = mem_q[addr[9:8]];
      3'd1: rdata = addr[3:0] == 4'd6 ? rxw[he] : st[he];
      3'd2: rdata = addr[1:0] == 2'd0 ? {28'd0, run} : addr[1:0] == 2'd1 ? {15'd0, fight, p2} : 32'h44554531;
      default: ;
    endcase
  end
  wire _unused = &{ena, 1'b0};
endmodule
`default_nettype wire
