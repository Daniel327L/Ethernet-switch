# Objective 

This project's goal is to familiarize myself with Ethernet protocol and switch before the CSSIC Hacks #27 Hackathon which centres around Ethernet switch design with FPGA.


# Structure

Below is the structure I am going to follow, the MAC block I will be using Alex Forencich's open source work.
![](Images/structure.png)


# Progress

--- 

> 12-12-2026
- Finished reusable `width_up.sv` module, this is for accumulating AXI 1 frame byte streams from MAC block and extend it into 64 frame byte.
- Purpose of this is to give headroom to switch to operate under heavy workload ( design is assuming GMII, which is 1Gbps = 125MHz x 8 bits per clk )
- Haven't verify but will do in next session. 

--- 

> 12-13-2026
- Implemented a cocotb testbench `tb_width_up.py` with Alex Forencich's cocotbext_axi which generates a source and sink for AXI stream. 
- Ran the test with different lenghts of the frame that lands in width_up module that are not multiples of 8, ranging from 1 to 64 bits.
- Test came back sucessful with all frame passing, which means it all detects and handles tlast successfully.
- Unfortunately, for overflow case, we'll need to monitor the overall behaviour after implmenting other module, so we'll skip for now.

![](Images/tb_width_up.png)
*tb_width_up passing*

---

> 12-14-2026
- Implemented reusable `async_FIFO.sv`, handles CDC between rx and tx.
- Haven't test it will do next session.
- Improve Makefile to include wildcards in test, wave, etc.

---

> 12-15-2026
- Implemented reusable `packet_FIFO.sv`, handles frame dropping, rollback, and hands off complete frame to the core beat by beat.
- Still haven't verified, will do later.

---

> 12-30-2026
- Implemented both async (`tb_async_FIFO.py`) and packet FIFO testbench (`tb_packet_FIFO.py`).
- Async testbnech seperates the tx and rx, tests include using different clk speed for both side, pushing capacity to full, and asynchronous paushing of either side. 
- Packet testbench is configured to always ready to recieve (`s_axis_tready`) which simulates the real life situation. Test includes normal back to back frame passing, which checks edge case such as maximum frame length reached and a partial last beat. Next is single beat frame cases, which is the busiest case for the packet_FIFO since every clk has a tlast. Then, a bad frame test which test whether or not the packet is dropping them correctly. and overflow case where the core is not ready to recieve. Finally, everything scrambled togehter with intermittent gap in between, including giant frames, bad frames, async_FIFO being idle, overflow etc.
- One thing to note is the simulation dosen't cover metastability, and we've picked 190 as the hard limit of maximum frame length.
- Wrote `width_down.sv` which hands off byte from a beat after the switch core, compiled but haven't test.

![](Images/async_tb.png)
*tb_async_FIFO passing*

![alt text](Images/packet_tb.png)
*tb_packet_FIFO passing*

--- 

