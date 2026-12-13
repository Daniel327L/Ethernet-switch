import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge
from cocotbext.axi import AxiStreamBus, AxiStreamSource, AxiStreamSink, AxiStreamFrame


async def reset(dut, cycles=5): #async reset button 
    dut.rx_rst.value = 1                      
    for _ in range(cycles):
        await RisingEdge(dut.rx_clk)
    dut.rx_rst.value = 0
    await RisingEdge(dut.rx_clk)


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def tb_width_up(dut):
    cocotb.start_soon(Clock(dut.rx_clk, 8, units="ns").start())

    source = AxiStreamSource(AxiStreamBus.from_prefix(dut, "s_axis"), dut.rx_clk, dut.rx_rst)
    sink   = AxiStreamSink  (AxiStreamBus.from_prefix(dut, "m_axis"), dut.rx_clk, dut.rx_rst)

    await reset(dut)

    # lengths chosen to stress tkeep/tlast: several are NOT multiples of the width ratio
    lengths = [1, 2, 3, 4, 5, 7, 8, 15, 16, 17, 63, 64]
    frames  = [bytes((i + n) & 0xFF for i in range(n)) for n in lengths]

    for payload in frames:
        await source.send(AxiStreamFrame(payload))

    for expected in frames:
        rx = await sink.recv()
        got = bytes(rx.tdata)
        assert got == expected, f"len {len(expected)}: {got.hex()} != {expected.hex()}"

    dut._log.info("all %d frames matched", len(frames))