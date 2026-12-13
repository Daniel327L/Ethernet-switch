# Objective 

This project's goal is to familiarize myself with Ethernet protocol and switch before the CSSIC Hacks #27 Hackathon which centres around Ethernet switch design with FPGA.


# Structure

Below is the structure I am going to follow, the MAC block I will be using Alex Forencich's open source work.
![](Images/structure.png)


# Progress

--- 

> 2026-12-12
- Finished `width_up` module, this is for accumulating AXI 1 frame byte streams from MAC block and extend it into 64 frame byte.
- Purpose of this is to give headroom to switch to operate under heavy workload ( design is assuming GMII, which is 1Gbps = 125MHz x 8 bits per clk )
- Haven't verify but will do in next session. 

--- 