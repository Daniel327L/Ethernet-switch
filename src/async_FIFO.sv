`default_nettype none

module async_FIFO#(
    parameter ADDR_W = 9; //control how big the FIFO regs are
)(
    input rx_clk, rx_rst, //the width_up side
    input tx_clk, tx_rst, //the core side
    input logic s_axis_tvalid, s_axis_tlast, s_axis_tuser,
    input logic [63:0] s_axis_tdata,
    input logic m_axis_tready,
    output logic [63:0] m_axis_tdata,
    output logic [7:0] m_axis_tkeep,
    output logic m_axis_tvalid, m_axis_tlast, m_axis_tuser,
);

//--------------------- FIFO storage --------------------------------------------
logic [73:0] FIFO_reg [ADDR_W - 1:0]; //4096 frame bytes capacity, can hold 2.7 of max frame, also tvalid is not stored
                                      //structure is tuser,tlast,tkeep,tdata (74 bits in total)

//---------------------- end of FIFO storage -------------------------------------

logic [ADDR_W:0] rd_cnt, rd_cnt_next, rd_cnt_gc; //gc = Gray code, it's 10 bit since top bit is use for tracking lap
logic [ADDR_W:0] wr_cnt, wr_cnt_next, wr_cnt_gc;
logic full;
logic empty;
logic rd_en;
logic out_valid;

//--------------------rx_clk domain-------------------------------------

    //need to write empty logic
assign rd_en = !empty && (!out_valid || m_axis_tready); //covers when output reg is emtpy or beat about to leave output reg.
assign rd_cnt_next = rd_cnt + rd_en;
assign m_axis_tvalid = out_valid;

always_ff@(posedge tx_clk) begin
    if(tx_rst) begin
        rd_cnt <= '0;
        rd_cnt_gc <= '0;
        out_valid <= '0;
    end else begin
        out_valid <= rd_en ? 1 :
                    m_axis_tready ? 0 :
                    out_valid;
        rd_cnt_gc <= rd_cnt_next ^ (rd_cnt_next >> 1);
        rd_cnt <= rd_cnt + (ADDW:0)'d1
    end
end

always_ff@(posedge tx_clk)begin
    if(rd_en) begin //normal loading into output reg
        m_axis_tdata <= FIFO_reg[rd_cnt[ADDW-1:0]][63:0]; 
        m_axis_tkeep <= FIFO_reg[rd_cnt[ADDW-1:0]][71:64];
        m_axis_tlast <= FIFO_reg[rd_cnt[ADDW-1:0:0]][72];
        m_axis_tuser <= FIFO_reg[rd_cnt[ADDW-1:0:0]][73];
    end
end
//-----------------------end of rx_clk domain--------------------------------


endmodule 