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


