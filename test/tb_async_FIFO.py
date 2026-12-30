"""
tb_async_FIFO -- dual-clock AXIS FIFO (rx_clk write side, tx_clk read side).

What it checks
  * every beat that goes in comes out exactly once, in order, unchanged
    (tdata, tkeep, tlast, tuser) -- across unrelated clocks, in both rate directions
  * capacity: with the reader stopped, exactly DEPTH + 1 beats are accepted
    (DEPTH slots + the 1 beat already pre-fetched into the output register)
  * full really asserts (s_axis_tready drops) and empty really stalls the output
  * AXIS output rules: data/tvalid hold while stalled, tkeep contiguous

Clocks: periods are chosen so they never line up (8 ns vs 6.4 / 20 / 4.4 ns), so the
edges slide past each other and the synchronizers see every phase relationship.
Note: no simulator models metastability -- a pass here proves the FIFO logic, not the CDC.
"""
import itertools
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge, Timer
from cocotbext.axi import AxiStreamBus, AxiStreamFrame, AxiStreamSink, AxiStreamSource

DEPTH = 512          # 1 << ADDR_W


# ------------------------------------------------------------------------ helpers
def tuser_of(rx):
    u = rx.tuser
    return int(any(u)) if isinstance(u, (list, tuple)) else int(bool(u))


def random_pause(p_pause):
    """Pause generator: paused (1) with probability p_pause each cycle."""
    while True:
        yield int(random.random() < p_pause)


def make_frames(n, min_len=1, max_len=600):
    """(bytes, tuser) pairs. The FIFO doesn't care about Ethernet, so test odd sizes too."""
    return [(random.randbytes(random.randint(min_len, max_len)), int(random.random() < 0.2))
            for _ in range(n)]


async def setup(dut, rx_ns, tx_ns, seed):
    random.seed(seed)
    cocotb.start_soon(Clock(dut.rx_clk, rx_ns, unit="ns").start())
    await Timer(1.3, unit="ns")                      # start the 2nd clock out of phase
    cocotb.start_soon(Clock(dut.tx_clk, tx_ns, unit="ns").start())

    source = AxiStreamSource(AxiStreamBus.from_prefix(dut, "s_axis"), dut.rx_clk, dut.rx_rst)
    sink = AxiStreamSink(AxiStreamBus.from_prefix(dut, "m_axis"), dut.tx_clk, dut.tx_rst)

    # both sides in reset together, each released on its own clock
    dut.rx_rst.value = 1
    dut.tx_rst.value = 1
    await ClockCycles(dut.rx_clk, 5)
    await ClockCycles(dut.tx_clk, 5)
    await RisingEdge(dut.rx_clk)
    dut.rx_rst.value = 0
    await RisingEdge(dut.tx_clk)
    dut.tx_rst.value = 0
    await ClockCycles(dut.rx_clk, 5)

    errors = []
    stats = {"full_cycles": 0, "accepted": 0}
    cocotb.start_soon(out_monitor(dut, errors))
    cocotb.start_soon(in_monitor(dut, stats))
    return source, sink, errors, stats


async def in_monitor(dut, stats):
    """Count accepted beats and cycles where the FIFO reported full (rx_clk domain)."""
    while True:
        await RisingEdge(dut.rx_clk)
        await ReadOnly()
        if int(dut.rx_rst.value):
            continue
        rdy = int(dut.s_axis_tready.value)
        if not rdy:
            stats["full_cycles"] += 1
        if rdy and int(dut.s_axis_tvalid.value):
            stats["accepted"] += 1


async def out_monitor(dut, errors):
    """AXIS output rules, sampled after each tx_clk edge for the cycle about to be clocked."""
    held = None
    while True:
        await RisingEdge(dut.tx_clk)
        await ReadOnly()
        v = int(dut.m_axis_tvalid.value)
        r = int(dut.m_axis_tready.value)
        if v:
            snap = (dut.m_axis_tdata.value.to_unsigned(), dut.m_axis_tkeep.value.to_unsigned(),
                    int(dut.m_axis_tlast.value), int(dut.m_axis_tuser.value))
        else:
            snap = None
        t = cocotb.utils.get_sim_time("ns")
        if held is not None and snap != held:
            errors.append(f"{t} ns: output changed or tvalid dropped while stalled")
        if v:
            keep, last = snap[1], snap[2]
            if keep == 0 or keep & (keep + 1):
                errors.append(f"{t} ns: non-contiguous tkeep {keep:08b}")
            elif not last and keep != 0xFF:
                errors.append(f"{t} ns: non-last beat with partial tkeep {keep:08b}")
        held = snap if (v and not r) else None


async def send_all(source, frames):
    for data, user in frames:
        await source.send(AxiStreamFrame(data, tuser=user))


async def recv_and_check(sink, frames, tag):
    for i, (data, user) in enumerate(frames):
        rx = await sink.recv()
        got = bytes(rx.tdata)
        assert got == data, (f"[{tag}] frame {i}: data mismatch (sent {len(data)} B, got {len(got)} B, "
                             f"first diff at byte {next((k for k, (a, b) in enumerate(zip(got, data)) if a != b), min(len(got), len(data)))})")
        assert tuser_of(rx) == user, f"[{tag}] frame {i}: tuser {tuser_of(rx)}, expected {user}"
    assert sink.empty(), f"[{tag}] extra frame(s) came out that were never sent"


def finish(dut, tag, frames, errors, stats, need_full=False):
    assert not errors, f"[{tag}] AXIS protocol: {errors[0]} (+{len(errors) - 1} more)"
    if need_full:
        assert stats["full_cycles"] > 0, f"[{tag}] FIFO never reported full -- backpressure path not exercised"
    dut._log.info(f"PASS [{tag}]: {len(frames)} frames / {sum(len(d) for d, _ in frames)} B intact, "
                  f"{stats['accepted']} beats accepted, full for {stats['full_cycles']} rx cycles")


async def run(dut, frames, source, sink, tag):
    send = cocotb.start_soon(send_all(source, frames))
    await recv_and_check(sink, frames, tag)
    await send


# -------------------------------------------------------------------------- tests
@cocotb.test(timeout_time=2, timeout_unit="ms")
async def test_basic_lengths(dut):
    """Every tail size (len % 8 = 0..7), single bytes, one-beat and multi-beat frames."""
    source, sink, errors, stats = await setup(dut, rx_ns=8, tx_ns=6.4, seed=1)
    lens = list(range(1, 25)) + [63, 64, 65, 1514]
    frames = [(random.randbytes(n), n % 3 == 0) for n in lens]
    await run(dut, frames, source, sink, "basic")
    finish(dut, "basic", frames, errors, stats)


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_capacity_exact(dut):
    """Reader stopped: the FIFO must accept exactly DEPTH + 1 beats (DEPTH slots plus the
    output register), refuse the rest, then deliver everything once the reader starts."""
    source, sink, errors, stats = await setup(dut, rx_ns=8, tx_ns=6.4, seed=2)
    sink.set_pause_generator(itertools.cycle([1]))               # core never ready
    big = random.randbytes((DEPTH + 100) * 8)                     # 612 beats, more than fits
    frames = [(big, 0)]
    send = cocotb.start_soon(send_all(source, frames))
    await ClockCycles(dut.rx_clk, 2000)                           # long enough to fill and settle
    assert stats["accepted"] == DEPTH + 1, (
        f"[capacity] reader stopped: accepted {stats['accepted']} beats, expected {DEPTH + 1} "
        f"({DEPTH} slots + 1 in the output register). Fewer = full asserts early / slot wasted; "
        f"more = OVERWRITE of unread data")
    assert int(dut.s_axis_tready.value) == 0, "[capacity] s_axis_tready still high with the FIFO full"
    sink.set_pause_generator(itertools.cycle([0]))               # now drain
    await recv_and_check(sink, frames, "capacity")
    await send
    finish(dut, "capacity", frames, errors, stats, need_full=True)


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_fast_writer_slow_reader(dut):
    """Write clock much faster than read clock + a stalling core: FIFO lives near full."""
    source, sink, errors, stats = await setup(dut, rx_ns=8, tx_ns=20, seed=3)
    sink.set_pause_generator(random_pause(0.3))
    frames = make_frames(150)
    await run(dut, frames, source, sink, "fast writer")
    finish(dut, "fast writer", frames, errors, stats, need_full=True)


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_fast_reader_slow_writer(dut):
    """Read clock much faster + a bursty source: FIFO lives near empty (underflow hunting)."""
    source, sink, errors, stats = await setup(dut, rx_ns=8, tx_ns=4.4, seed=4)
    source.set_pause_generator(random_pause(0.5))
    frames = make_frames(150)
    await run(dut, frames, source, sink, "fast reader")
    finish(dut, "fast reader", frames, errors, stats)


@cocotb.test(timeout_time=30, timeout_unit="ms")
async def test_random_both_sides(dut):
    """Close-but-unrelated clocks, random gaps on both sides, lots of traffic."""
    source, sink, errors, stats = await setup(dut, rx_ns=8, tx_ns=7.3, seed=5)
    source.set_pause_generator(random_pause(0.2))
    sink.set_pause_generator(random_pause(0.4))
    frames = make_frames(300)
    await run(dut, frames, source, sink, "random")
    finish(dut, "random", frames, errors, stats)