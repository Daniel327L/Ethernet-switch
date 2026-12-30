`default_nettype  none 

module packet_FIFO #(
    parameter ADDR_W = 9 //same with async_FIFO
)(
    input logic core_clk, core_rst, //from the core
    input logic [63:0] s_axis_tdata,
    input logic [7:0] s_axis_tkeep,
    input logic s_axis_tlast, s_axis_tuser, s_axis_tvalid,
    input logic m_axis_tready, //from the core 
    output logic s_axis_tready,
    output logic [63:0] m_axis_tdata,
    output logic [7:0] m_axis_tkeep,
    output logic m_axis_tlast, m_axis_tvalid
); // this module I can integrate into async_FIFO, for future maybe

logic [72:0] FIFO_reg [0:(1<<ADDR_W)-1]; //{tlast, tkeep, tdata}, tuser dosen't get stored since core never reads bad frames
logic [72:0] rd_reg;

logic [ADDR_W:0] rd_cnt, committed_cnt, wr_cnt;
logic rd_en, wr_en;
logic beat_in;
logic too_big;
logic out_valid;
logic drop_flag;
logic [31:0] drop_cnt;
logic [7:0] beat_cnt;
logic full, empty;

assign m_axis_tvalid = out_valid; 
assign s_axis_tready = '1; //always ready since you can't overflow upstream 

assign too_big = (beat_cnt == 8'd190) && beat_in;
assign empty = (rd_cnt == committed_cnt); 
assign full = (wr_cnt[ADDR_W] ^ rd_cnt[ADDR_W]) && (wr_cnt[ADDR_W-1:0] == rd_cnt[ADDR_W-1:0]); 


assign rd_en = !empty && (!out_valid || m_axis_tready); //this is for the core to read the ouput reg
assign wr_en = beat_in && !full && !drop_flag && !too_big && !s_axis_tuser; //for this module to write into its entries
assign beat_in = s_axis_tready && s_axis_tvalid;




always_ff@ (posedge tx_clk) begin
    if(tx_rst) begin       
        committed_cnt <= '0;
        wr_cnt <= '0;
        drop_cnt <= '0;
        beat_cnt <= '0;
        drop_flag <= '0;
    end else if (beat_in && drop_flag) begin
        if(s_axis_tlast) begin
            drop_flag <= '0;
        end
    end else if (beat_in && (full || too_big || s_axis_tuser)) begin
        wr_cnt <= committed_cnt; //roll back to committed_cnt
        beat_cnt <= '0;
        drop_cnt <= drop_cnt + 32'd1;
        if(!s_axis_tlast) begin
            drop_flag <= '1;
        end
    end else if (wr_en) begin
        beat_cnt <= beat_cnt + 8'd1; //advance beat count to check too_big frame
        wr_cnt <= wr_cnt + (ADDR_W+1)'(1);
        if(s_axis_tlast) begin
            committed_cnt <= wr_cnt+ (ADDR_W+1)'(1); //the committed_cnt includes the next beat where wr_cnt is on, so core should read till there   
            beat_cnt <= '0;
        end
    end 
end


always_ff@(posedge tx_clk) begin
    if(tx_rst) begin
        rd_cnt <= '0;
        out_valid <= '0;
    end else begin
        out_valid <= rd_en ? '1 :
                 m_axis_tready ? '0 :
                 out_valid;
        rd_cnt <= rd_cnt + (ADDR_W+1)'(rd_en); //advance rd_cnt only rd_en
    end
end

always_ff@(posedge tx_clk) begin //BRAM wr and rd
    if(wr_en)begin
        FIFO_reg[wr_cnt[ADDR_W-1:0]] <= {s_axis_tlast ,s_axis_tkeep, s_axis_tdata};
    end
    if(rd_en) begin
        rd_reg <= FIFO_reg[rd_cnt[ADDR_W-1:0]];
    end
end

assign m_axis_tlast = rd_reg[72];
assign m_axis_tkeep = rd_reg[71:64];
assign m_axis_tdata = rd_reg[63:0];


endmodule  

`default_nettype wire
