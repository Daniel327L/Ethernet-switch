`default_nettype none

module async_FIFO #(
    parameter ADDR_W = 9 //control how big the FIFO regs are
)(
    input logic rx_clk, rx_rst, //the width_up side
    input logic tx_clk, tx_rst, //the core side
    input logic s_axis_tvalid, s_axis_tlast, s_axis_tuser, 
    input logic [63:0] s_axis_tdata, 
    input logic [7:0] s_axis_tkeep,
    input logic m_axis_tready, //from core
    output logic s_axis_tready, //goes to width_up
    output logic [63:0] m_axis_tdata,
    output logic [7:0] m_axis_tkeep,
    output logic m_axis_tvalid, m_axis_tlast, m_axis_tuser
);

logic [73:0] FIFO_reg [0:(1<<ADDR_W)-1]; //4096 frame bytes capacity, can hold 2.7 of max frame, also tvalid is not stored
logic [73:0] rd_reg;                     //structure is tuser,tlast,tkeep,tdata (74 bits in total)

logic [ADDR_W:0] rd_cnt, rd_cnt_next, rd_cnt_gc, rd_cnt_gc1, rd_cnt_gc_safe ; //gc = Gray code, it's 10 bit since top bit is use for tracking lap
logic [ADDR_W:0] wr_cnt, wr_cnt_next, wr_cnt_gc, wr_cnt_gc1, wr_cnt_gc_safe;
logic full;
logic empty;
logic rd_en, wr_en;
logic out_valid;

//-----------------------CDC area-----------------------------------------

always_ff@(posedge tx_clk) begin
    if(tx_rst) begin 
        wr_cnt_gc1 <= '0;
        wr_cnt_gc_safe <= '0;
    end else begin
        wr_cnt_gc1 <= wr_cnt_gc; //We use Gray code so that it can cross domain safely, only one bit change
        wr_cnt_gc_safe <= wr_cnt_gc1;
    end
end

always_ff@(posedge rx_clk) begin
    if(rx_rst) begin 
        rd_cnt_gc1 <= '0;
        rd_cnt_gc_safe <= '0;
    end else begin
        rd_cnt_gc1 <= rd_cnt_gc; 
        rd_cnt_gc_safe <= rd_cnt_gc1;
    end
end

//-----------------------end of CDC area-------------------------------------


//-----------------------rx_clk domain-----------------------------------------

assign full = (wr_cnt_gc [ADDR_W:ADDR_W-1] == ~rd_cnt_gc_safe[ADDR_W:ADDR_W-1]) && (wr_cnt_gc [ADDR_W-2:0] == rd_cnt_gc_safe[ADDR_W-2:0]);
assign wr_cnt_next = wr_cnt + (ADDR_W+1)'(wr_en);  //full = when wr counter caught up to rd counter
assign wr_en = !full && s_axis_tvalid;
assign s_axis_tready = !full;


always_ff@(posedge rx_clk) begin
    if(rx_rst) begin
        wr_cnt <= '0;
        wr_cnt_gc <= '0;
    end else begin 
        wr_cnt <= wr_cnt_next;
        wr_cnt_gc <= wr_cnt_next ^ (wr_cnt_next >> 1); //Convert from binary to gray code
    end
end

always_ff@(posedge rx_clk) begin
    if(wr_en) begin
        FIFO_reg[wr_cnt[ADDR_W-1:0]] <= {s_axis_tuser, s_axis_tlast, s_axis_tkeep, s_axis_tdata};
    end
end

//----------------------end of rx_clk domain-----------------------------------

//--------------------tx_clk domain-------------------------------------

assign empty = rd_cnt_gc == wr_cnt_gc_safe; //empty = rd counter caught up to wr counter
assign rd_en = !empty && (!out_valid || m_axis_tready); //covers when output reg is emtpy or beat about to leave output reg.
assign rd_cnt_next = rd_cnt + (ADDR_W+1)'(rd_en);
assign m_axis_tvalid = out_valid;

always_ff@(posedge tx_clk) begin
    if(tx_rst) begin
        rd_cnt <= '0;
        rd_cnt_gc <= '0;
        out_valid <= '0;
    end else begin
        out_valid <= rd_en ? '1 :
                    m_axis_tready ? '0 :
                    out_valid;
        rd_cnt <= rd_cnt_next;
        rd_cnt_gc <= rd_cnt_next ^ (rd_cnt_next >> 1); 
    end
end

assign m_axis_tdata = rd_reg[63:0];
assign m_axis_tkeep = rd_reg[71:64]; 
assign m_axis_tlast = rd_reg[72];
assign m_axis_tuser = rd_reg[73];

always_ff@(posedge tx_clk)begin
    if(rd_en) begin //normal loading into output reg
        rd_reg <= FIFO_reg[rd_cnt[ADDR_W-1:0]];
    end
end

//-----------------------end of tx_clk domain--------------------------------


endmodule

`default_nettype wire
