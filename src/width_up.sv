`default_nettype none

module width_up(
    input logic rx_clk, rx_rst,
    input logic s_axis_tvalid, s_axis_tlast, s_axis_tuser,
    input logic [7:0] s_axis_tdata,
    input logic m_axis_tready,
    output logic [63:0] m_axis_tdata,
    output logic [7:0] m_axis_tkeep,
    output logic m_axis_tvalid, m_axis_tlast, m_axis_tuser
);

logic [63:0] acc_data;
logic [2:0] lane_cnt;
logic err_flag;
logic [63:0] out_data;
logic [7:0] out_keep;
logic out_last, out_user, out_valid;
logic drop_flag;
logic terminate_pending;

logic can_load;
assign can_load = !out_valid || m_axis_tready; //signal to decide can you load into the output regs

logic byte_in;
logic beat_done;
assign byte_in = s_axis_tvalid && !drop_flag;
assign beat_done = (lane_cnt == 3'd7 || s_axis_tlast) && byte_in; 

logic handshake; //for clearing out_valid
assign handshake = out_valid && m_axis_tready;

logic load_term;
logic load_beat;
logic overflow;
assign load_term = terminate_pending && can_load;
assign load_beat = beat_done && can_load && !terminate_pending;
assign overflow  = beat_done && !load_beat;


always_ff@(posedge rx_clk) begin
    if(rx_rst) begin
        acc_data <= '0;
        lane_cnt <= '0;
        err_flag <= '0;
        out_data <= '0;
        out_keep <= '0;
        out_last <= '0;
        out_user <= '0;
        out_valid <= '0;
        drop_flag <= '0;
        terminate_pending <= '0;
    end else begin
        if(handshake) begin
            out_valid <= '0;
        end

        if(s_axis_tlast && s_axis_tvalid) begin
            err_flag <= '0;
        end else if(s_axis_tuser && s_axis_tvalid) begin
            err_flag <= '1;
        end

        if(drop_flag && s_axis_tlast && s_axis_tvalid) begin
            drop_flag <= '0;
        end

        if(load_term) begin //if this runs load_beat dosen't
                terminate_pending <= '0;
                out_last <= '1;
                out_user <= '1;
                out_keep <= 8'b1;
                out_valid <= '1;
        end

        if(load_beat) begin // normal loading
            out_data <= acc_data; //because we move the acc data plus the last lane straight to the output reg 
            out_data [lane_cnt*8 +: 8]<= s_axis_tdata;
            lane_cnt <= '0; //reset lane_cnt to 0 after reaching 7
            acc_data <= '0; 
            out_keep <= ((1 << (lane_cnt + 1)) - 1); //keeps track of which lane contains real data
            out_valid <= '1;
            out_last <= s_axis_tlast;
            out_user <= err_flag || s_axis_tuser;
        end else if(overflow) begin
            lane_cnt <= '0; 
            acc_data <= '0;
            terminate_pending <= '1; //a terminating beat is owed, this is for frame that is bad and need to throw away in later stage
            if(!s_axis_tlast) begin
                drop_flag <= '1; //dump all incoming bytes until tlast
            end
        end else if (byte_in) begin
            acc_data [lane_cnt*8 +: 8] <= s_axis_tdata; //this is for when beat is not done, still filling up lanes
            lane_cnt <= lane_cnt + 1;
        end
    end
end

    //output is kept combinational to avoid gap 
    assign m_axis_tvalid = out_valid; //to let next module know the beat is valid to send 
    assign m_axis_tdata = out_data;
    assign m_axis_tkeep = out_keep;
    assign m_axis_tlast = out_last; //to signal the beat contains the last part of the frame
    assign m_axis_tuser = out_user; 


endmodule

`default_nettype wire
