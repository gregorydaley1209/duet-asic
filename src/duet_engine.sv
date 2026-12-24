/* Duet engine: one role-symmetric protocol engine.
 * An instruction names what happens on a wire and which role owns it. If this engine's live role is
 * the owner it performs the action; otherwise it observes it. Fixed cost: 2 clocks per instruction.
 * SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module duet_engine (
    input  wire        clk, rst_n,
    input  wire        run,          // low: hold in the start state
    input  wire [1:0]  role,         // 0 = A, 1 = B, 2 = monitor, 3 = relay (an A on side X, a B on side Y)
    input  wire [3:0]  od,           // logical pins that are open drain
    input  wire [3:0]  stretch,      // relay: the open-drain clock pin that side Y may hold low
    input  wire [7:0]  mval, mmask,  // MATCH compares r0 with these
    input  wire [15:0] tmo,          // 0 = no timeout
    input  wire        lose_b,       // a role that loses arbitration becomes B instead of monitor
    input  wire [6:0]  lcfg,         // {CRC starts at ones, invert CRC, NRZI, stuff on equal bits, stuff length}
    input  wire [15:0] poly0, poly1, res0, res1,
    output reg  [7:0]  pc,
    input  wire [31:0] ir,           // memory output, valid while v = 1
    input  wire [3:0]  pinsx, pinsy, // synchronised logical pins; side Y is used by relays only
    output wire [3:0]  dx, ox,       // value and enable, side X
    output wire [3:0]  dy, oy,       // value and enable, side Y
    input  wire [9:0]  tx_data,      // {select, byte}
    input  wire        tx_valid,
    output wire        tx_pop, tx_flush,
    output wire [10:0] rx_data,      // {tag, byte}
    output wire        rx_push,
    input  wire        rx_full,
    output reg  [1:0]  live,
    output reg         halted, lost, timeout, ovf
`ifdef FORMAL
    , output wire f_rm, output wire [3:0] f_d, output wire [80:0] f_shared, output wire [16:0] f_check, output wire f_v, f_done, f_sender
`endif
);
  localparam [3:0] EDGE=1, CHOICE=2, PUT=3, GET=4, LOAD=5, SET=6, LOOP=7, JIF=8, JMP=9, PUSH=10, MATCH=11, ROLE=12, DRV=13, TICK=14, LINE=15;
  localparam [1:0] MON=2, NOBODY=3;

  reg v, fired;
  reg [3:0] d, oe;

  // Relay: ownership is the direction control. fx / fy: forward X to Y / Y to X. rm / rv: bit being replaced.
  wire relay = role == 2'd3;
  reg  [3:0] fx, fy, rm, rv; reg rep, taint; reg [1:0] rown;
  // Clock stretching. After A's falling edge the relay holds side X low itself (hd). When the program says the clock
  // rises, it releases side Y (ry), waits until Y is really high, and only then lets go of side X.
  reg hd, ry; wire [3:0] hx = {4{hd}} & stretch, hy = {4{ry}} & stretch;
  wire [3:0] pins = relay ? (pinsx & ~fy) | (pinsy & fy) : pinsx;     // look at the side that is talking
  wire [3:0] vx = (pinsy & ~rm) | (rv & rm), vy = ((pinsx | hy) & ~rm) | (rv & rm);
  assign dx = relay ? vx & ~hx : d;   assign ox = relay ? (fy & ~(od & vx)) | hx : oe;
  assign dy = vy;               assign oy = relay ? fx & ~(od & vy) : 4'd0;
  reg [15:0] t;
  reg [7:0] sh, r0, r1, cnt; reg [3:0] snap;
  reg [1:0] sel;
  // Line state. All of it is computed from sampled bits, so every role holds the same values.
  reg [7:0] cy, hold; reg [15:0] crc; reg psel, stf, serr, eop, lev, lb, trk; reg [2:0] cons; reg [1:0] lp; reg pl; reg [7:0] age;

  function automatic [7:0] rev(input [7:0] x);
    rev = {x[0],x[1],x[2],x[3],x[4],x[5],x[6],x[7]};
  endfunction

  wire [3:0]  op   = ir[31:28];
  wire [1:0]  own  = ir[27:26];
  wire [1:0]  pa   = ir[24:23];         // 4 logical pins; the third address bit is reserved
  wire        val  = ir[22];
  wire [15:0] at   = ir[15:0];
  wire [1:0]  ownb = ir[19:18];
  wire [1:0]  pb   = (op == CHOICE) ? ir[20:19] : ir[21:20];
  wire        mine = own == live && !own[1];     // only A and B can own anything
  wire        mineb = ownb == live && !ownb[1];
  wire        due  = t >= at;
  wire        ba   = pins[pa], bb = pins[pb];
  wire        ex   = run & v & ~halted;

  wire expired  = (op == EDGE || op == CHOICE) && ir[18] && tmo != 0 && t >= tmo;
  wire edge_rdy = tx_valid || !ir[16];                  // `ready`: drive only with something to send
  wire edge_hit = ba == val && (fired || !mine || ir[17]);  // `any`: accept somebody else's edge
  wire hit_a    = ba == val && snap[pa] != val;
  wire hit_b    = bb != snap[pb];
  wire useb     = !(ownb == NOBODY && pb == 0);         // PUT: second pin present
  wire [7:0] sh1 = mine ? {sh[6:0],1'b0} : sh;
  wire bad = (mine && d[pa] != ba) || (mineb && d[pb] != bb);
  wire [7:0] picked = ir[26] ? ir[7:0] : ir[27] ? r1 : r0;
  wire stall = mine && ir[25] && ir[24] && !tx_valid;
  wire [7:0] ld = (ir[25] && tx_valid) ? tx_data[7:0] : ir[7:0];

  wire ln = ir[16], diff = ir[22], raw = ir[21], crcf = ir[20], fold = ir[19], eopf = ir[18];
  wire [1:0] p2 = pa + 2'd1;
  wire same_m = lcfg[3], nrzi = lcfg[4], inv = lcfg[5];
  wire pend  = lcfg[2:0] != 0 && cons == lcfg[2:0];     // the next bit is a stuff bit
  wire isst  = pend && !raw;
  wire txb   = isst ? (same_m & ~lb) : crcf ? crc[15] ^ inv : sh[7];
  wire txl   = nrzi ? (txb ? lev : ~lev) : txb;
  wire rxb   = nrzi ? (ba == lev) : ba;
  wire rxeop = eopf && diff && !ba && !pins[p2];
  wire txeop = eopf && sel == 2'd3;
  // A sender folds the bit it meant to send, so damage on the wire makes the two CRCs differ.
  wire meant = nrzi ? (d[pa] == lev) : d[pa];
  wire fb    = crc[15] ^ ((mine && !ir[17]) ? meant : (relay && rm[pa]) ? rv[pa] : rxb) ^ (inv & crcf);
  wire [15:0] poly = psel ? poly1 : poly0;
  wire [7:0] ae = (pins[lp] != pl) ? 8'd0 : age;         // clocks since the line last moved
  // All-ones start value, limited to the width of the CRC: from the polynomial's lowest term upwards.
  wire [15:0] pinit = ir[8] ? poly1 : poly0;
  wire [15:0] ones  = pinit | (~pinit + 16'd1);
  wire moved = !mine && ba != trk;                      // someone else's edge: resynchronise
  wire [7:0] cs  = ir[27] ? cy : cnt;
  wire [7:0] csn = (ir[26] && stf) ? cs : cs - 8'd1;
  wire ckb   = ir[25] && ir[9] && tx_valid && tx_data[9];  // select 2 or 3 with CRC bytes enabled

  wire norev = ir[9] && (tx_valid ? tx_data[9] : ir[8]);   // CRC and end-of-packet items are not bit-reversed

  assign tx_pop   = ex && op == LOAD && (mine || relay) && ir[25] && tx_valid;
  assign tx_flush = ex && op == GET && due && ir[17] && (ln ? (mine && d[pa] != ba) : bad);
  assign rx_push  = ex && op == PUSH && !rx_full;
  assign rx_data  = {ir[18:16], ir[25] ? rev(picked) : picked};

  reg       done;
  reg [7:0] nx;
  always @* begin
    done = 1'b1; nx = pc + 8'd1;
    case (op)
      EDGE:   done = edge_hit;
      CHOICE: begin done = hit_a || hit_b; nx = pc + (hit_a ? 8'd1 : bb ? 8'd2 : 8'd3); end
      PUT, GET: done = due;
      LOAD:   done = !stall;
      LOOP:   if (csn != 0 || (ir[26] && pend)) nx = ir[7:0];
      TICK:   done = due || moved;
      LINE:   if ((ir[27:26] == 2'd1 && (serr || crc != (psel ? res1 : res0))) || (ir[27:26] == 2'd2 && eop)) nx = ir[7:0];
      JIF:    if (((ir[26] ? cy : ir[27] ? r1 : r0) & ir[23:16]) == ir[15:8]) nx = ir[7:0];
      JMP:    nx = ir[7:0];
      default: ;
    endcase
  end

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      pc<=0; v<=0; t<=0; fired<=0; sh<=0; sel<=0; r0<=0; r1<=0; cnt<=0; snap<=0; d<=0; oe<=0;
      cy<=0; hold<=0; crc<=0; psel<=0; stf<=0; serr<=0; eop<=0; lev<=1'b1; lb<=1'b1; trk<=1'b1; cons<=0; lp<=0; pl<=1'b1; age<=0;
      fx<=0; fy<=0; rm<=0; rv<=0; rep<=0; taint<=0; rown<=0; hd<=0; ry<=0;
      live<=0; halted<=0; lost<=0; timeout<=0; ovf<=0;
    end else if (!run) begin
      pc<=0; v<=0; t<=0; fired<=0; sh<=0; sel<=0; r0<=0; r1<=0; cnt<=0; snap<=0; d<=0; oe<=0;
      cy<=0; hold<=0; crc<=0; psel<=0; stf<=0; serr<=0; eop<=0; lev<=1'b1; lb<=1'b1; trk<=1'b1; cons<=0; lp<=0; pl<=1'b1; age<=0;
      fx<=0; fy<=0; rm<=0; rv<=0; rep<=0; taint<=0; rown<=0; hd<=0; ry<=0;
      live<=relay ? MON : role; halted<=0; lost<=0; timeout<=0; ovf<=0;
    end else if (!halted) begin
      if (t != 16'hffff) t <= t + 16'd1;
      pl <= pins[lp]; age <= (ae == 8'hff) ? ae : ae + 8'd1;
      if (!v) v <= 1'b1;
      else if (expired) begin
        timeout<=1'b1; oe<=0; live<=relay ? MON : role; fx<=0; fy<=0; rm<=0; rep<=0; taint<=0; hd<=0; ry<=0; fired<=0; pc<=0; v<=0; t<=0;
      end else begin
        if (done) begin pc <= nx; v <= 1'b0; end
        if (relay) begin
          if (op == EDGE || (op == DRV && !fx[pa] && !fy[pa]) || op == CHOICE || (op == PUT && due)) begin
            fx[pa]<=own==2'd0; fy[pa]<=own==2'd1; rm[pa]<=1'b0;
            if (op == CHOICE) begin fx[pb]<=own==2'd0; fy[pb]<=own==2'd1; rm[pb]<=1'b0; end
            if (op == PUT && ln && diff) begin fx[p2]<=own==2'd0; fy[p2]<=own==2'd1; rm[p2]<=1'b0; end
            if (op == PUT && !ln && useb) begin fx[pb]<=ownb==2'd0; fy[pb]<=ownb==2'd1; rm[pb]<=1'b0; end
          end
          if (op == PUT && due) begin
            if (rep && rown == own && !(ln && crcf)) begin
              rm[pa]<=1'b1; rv[pa]<=sh[7]; sh<={sh[6:0],1'b0}; if (ln) taint<=1'b1;
            end else if (ln && crcf && taint) begin rm[pa]<=1'b1; rv[pa]<=crc[15]^inv; end
            else if (!ln && useb && rep && rown == ownb) begin rm[pb]<=1'b1; rv[pb]<=sh[7]; sh<={sh[6:0],1'b0}; end
          end
          if (op == LOAD) begin                       // one queued item per byte; select 1 replaces it
            if (ir[25] && tx_valid && tx_data[9:8] == 2'd1) begin rep<=1'b1; rown<=own; sh<=ir[23] ? rev(tx_data[7:0]) : tx_data[7:0]; end
            else if (rown == own) rep<=1'b0;
          end
          if (op == LINE && ir[27:26] == 0) taint<=1'b0;
          if (own == 2'd0 && stretch[pa]) begin
            if (op == EDGE) begin
              if (edge_hit) begin hd<=!val; ry<=1'b0; end
              else if (val && hd && ry && pinsy[pa]) hd<=1'b0;
              else if (val && hd && due) ry<=1'b1;
            end
            if (op == CHOICE && hit_a && !val) hd<=1'b1;
          end
        end
        case (op)
          EDGE: begin
            if (mine && !fired && due && edge_rdy) begin d[pa]<=val; oe[pa]<=!(val && od[pa]); fired<=1'b1; end
            if (edge_hit) begin
              t<=0; fired<=1'b0;
              if (mine && !edge_rdy) begin live <= lose_b ? 2'd1 : MON; oe<=0; end
            end
          end
          CHOICE: begin
            if (mine && !fired && due) begin
              fired<=1'b1;
              if (sel == 0) begin d[pa]<=val; oe[pa]<=!(val && od[pa]); end
              else begin d[pb]<=(sel==2'd1); oe[pb]<=!(sel==2'd1 && od[pb]); end
            end
            if (done) begin t<=0; fired<=1'b0; end
          end
          PUT: if (relay) ;
          else if (ln) begin
            if (due) begin
              oe[pa] <= mine && (txeop || !(txl && od[pa]));
              if (mine) d[pa] <= txl && !txeop;
              if (diff) begin
                oe[p2] <= mine && (txeop || !(!txl && od[p2]));
                if (mine) d[p2] <= !txl && !txeop;
              end
              if (mine && !txeop && !isst && !crcf) sh <= {sh[6:0],1'b0};
            end
          end else if (due) begin
            oe[pa] <= mine && !(sh[7] && od[pa]);
            if (mine) d[pa] <= sh[7];
            if (useb) begin
              oe[pb] <= mineb && !(sh1[7] && od[pb]);
              if (mineb) d[pb] <= sh1[7];
            end
            sh <= (useb && mineb) ? {sh1[6:0],1'b0} : sh1;
          end
          GET: if (ln) begin
            if (due) begin
              snap<=pins; trk<=ba; eop<=rxeop;
              if (!rxeop) begin
                lev<=ba; lb<=rxb; stf<=isst;
                if (isst) begin
                  if (same_m ? rxb == lb : rxb) serr<=1'b1;
                  cons<={2'b0,same_m};
                end else begin
                  r0<={r0[6:0],rxb};
                  if (fold) crc <= {crc[14:0],1'b0} ^ (fb ? poly : 16'd0);
                  if (!raw) cons <= (same_m ? rxb == lb : rxb) ? cons + 3'd1 : {2'b0,same_m};
                end
              end
              if (mine && d[pa] != ba) begin
                lost<=1'b1;
                if (ir[17]) begin live <= lose_b ? 2'd1 : MON; oe<=0; end
                else serr<=1'b1;
              end
            end else if (moved) begin t<={8'd0,ae}; trk<=ba; end
          end else if (due) begin
            snap<=pins; r0<={r0[6:0],ba}; r1<={r1[6:0],bb};
            if (bad) begin
              lost<=1'b1;
              if (ir[17]) begin live<=MON; oe<=0; end
            end
          end
          LOAD: if (mine && !stall) begin
            sh  <= (ckb && !tx_data[8]) ? (sel == 2'd2 ? hold : crc[15:8]) ^ {8{inv}} : (ir[25] && ir[23] && !norev) ? rev(ld) : ld;
            if (ckb && !tx_data[8] && sel != 2'd2) hold <= crc[7:0];
            sel <= !ir[25] ? ir[9:8] : tx_valid ? tx_data[9:8] : {&ir[9:8], ir[8]};
          end
          SET:  if (ir[27]) cy <= ir[7:0] & (ir[26] ? r0 : 8'hff); else cnt <= ir[7:0] & (ir[26] ? r0 : 8'hff);
          LOOP: if (ir[27]) cy <= csn; else cnt <= csn;
          TICK: if (done) begin t <= moved ? {8'd0,ae} : 16'd0; trk<=ba; lp<=pa; end
          LINE: if (ir[27:26] == 0) begin psel<=ir[8]; lp<=pa; crc<=lcfg[6] ? ones : 16'd0; cons<=0; stf<=0; serr<=0; eop<=0; lev<=ba; lb<=1'b1; end
          PUSH: if (rx_full) ovf <= 1'b1;
          MATCH: if (mine && |((r0 ^ mval) & mmask)) begin live<=MON; oe<=0; end
          ROLE: if (!relay && (own == NOBODY || own == role)) live <= role;
          DRV:  if (mine) begin d[pa]<=val; oe[pa]<=!(val && od[pa]); end
          JIF, JMP: ;
          default: begin halted<=1'b1; pc<=pc; v<=v; end
        endcase
      end
    end
`ifdef FORMAL
  assign f_shared = {pc, r0, r1, cnt, cy, snap, psel, stf, eop, lev, lb, cons, 29'd0};
  assign f_d = d;
  assign f_rm = relay && rm[pa];
  assign f_check  = {crc, serr};
  assign f_v = v; assign f_done = done; assign f_sender = mine && op == GET && ln;
`endif
endmodule
`default_nettype wire
