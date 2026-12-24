`timescale 1ns/1ps
module tb; reg clk=0,rst_n=0,ena=1; reg [7:0] ui_in=8'hfc; reg [7:0] ext_low=0; reg [7:0] pull=8'hff; wire [7:0] uo_out,uio_out,uio_oe;
  wire [7:0] uio_in; genvar i; generate for(i=0;i<8;i=i+1) assign uio_in[i]=ext_low[i]?1'b0:uio_oe[i]?uio_out[i]:pull[i]; endgenerate  // board pull-ups, or pull-downs where pull is 0
  tt_um_gdaley_duet user_project(.*);
endmodule
