`default_nettype none 

module width_down(
    input logic tx_clk, tx_rst,
    input logic [63:0] s_axis_tdata,
    input logic s_axis_tlast, s_axis_tvalid, s_axis_tuser, //s_axis_tuser is just 0 since packet dropped all bad beat and frames
    input logic [7:0] s_axis_tkeep,
    input logic m_axis_tready,
    output logic s_axis_tready,
    output logic [7:0] m_axis_tdata,
    output logic m_axis_tlast, m_axis_tvalid, m_axis_tuser //no tkeep since we are sending to slave byte by byte, also include tuser just incase width_down needs it.
);

logic [63:0] reg_tdata;
logic [8:0] pad_tkeep;
logic [7:0] reg_tkeep;
logic reg_tlast;
logic reg_tuser;
logic [2:0] lane_cnt;
logic done;
logic beat_finished;
logic load;
logic out_valid;

assign pad_tkeep = {1'b0, reg_tkeep}; //becuase we want to check if the tkeep in lane_cnt + 1 is 0 or not, which overflow if reg_tkeep[8]
assign done = (!pad_tkeep[4'(lane_cnt)+ 4'd1] || lane_cnt == 3'd7); //reached final valid byte
assign beat_finished = done && out_valid && m_axis_tready; 

assign load = s_axis_tready && s_axis_tvalid; 


always_ff@(posedge tx_clk) begin
    if (tx_rst) begin
        reg_tdata <= '0;
        reg_tkeep <= '0;
        reg_tlast <= '0;
        reg_tuser <= '0;
        lane_cnt <= '0;
        out_valid <= '0;
    end else if(load)begin //signal for getting new beat into reg
        reg_tdata <= s_axis_tdata;
        reg_tkeep <= s_axis_tkeep;
        reg_tlast <= s_axis_tlast;
        reg_tuser <= s_axis_tuser;
        out_valid <= 1'd1;
        lane_cnt <= '0;
    end else if(beat_finished) begin  //case for when no beat to load 
        lane_cnt <= '0;
        out_valid <= '0; //nothing load, so reg is emtpy
    end else if(m_axis_tready && out_valid) begin
        lane_cnt <= lane_cnt + 3'd1;
    end
end

//output is kept combinational to avoid gap 
assign s_axis_tready = !out_valid || beat_finished; //only put new stuff into reg when output is emtpy or a beat is finished being read.
assign m_axis_tdata = reg_tdata[lane_cnt*8 +: 8];
assign m_axis_tvalid = out_valid;
assign m_axis_tlast =  reg_tlast && done;   
assign m_axis_tuser = reg_tuser;


endmodule

`default_nettype wire

