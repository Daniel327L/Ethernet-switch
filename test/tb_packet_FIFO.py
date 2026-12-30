"""
tb_packet_FIFO -- store-and-forward frame FIFO (single clock, tx_clk).

Policy under test
  * s_axis_tready is always 1; the FIFO drops whole frames itself
  * a frame comes out only if: no tuser on any beat, <= 190 beats, and it fit in the FIFO
  * a frame that comes out is complete, unchanged, in order -- never a partial or bad one
  * every frame sent is either delivered or counted once in drop_cnt

Monitors (run in every test)
  * store-and-forward: no frame starts on the output before its own tlast was accepted
  * no gaps inside an output frame: once the first beat is out, tvalid stays high to tlast
  * AXIS output rules: hold while stalled, contiguous tkeep, full tkeep on non-last beats
"""
import itertools
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge
from cocotbext.axi import AxiStreamBus, AxiStreamSink

CLK_NS = 6.4
MAX_BEATS = 190                     # 1520 B


# --------------------------------------------------------------------- frames
def frame(n_bytes, kind="good", bad_beat=None):
    """kind: good | bad_last (tuser on tlast) | bad_mid (tuser on one middle beat)."""
    return {"data": random.randbytes(n_bytes), "kind": kind, "bad_beat": bad_beat}


def n_beats(f):
    return (len(f["data"]) + 7) // 8


def eligible(f):
    """Would this frame be delivered if there were room?"""
    return f["kind"] == "good" and n_beats(f) <= MAX_BEATS


def random_frame():
    r = random.random()
    n = random.choice([random.randint(1, 64), random.randint(60, 1520), 1514, 1520])
    if r < 0.10:
        return frame(n, "bad_last")
    if r < 0.15 and n > 16:
        return frame(n, "bad_mid", bad_beat=random.randrange(1, (n + 7) // 8 - 1))
    if r < 0.20:
        return frame(random.randint(1521, 3000))           # giant
    return frame(n)


# --------------------------------------------------------------------- driver
async def drive(dut, frames, gap=lambda: 0, intra_gap=lambda: 0):
    """Drive s_axis beat by beat (tready is always 1, so every tvalid beat is accepted).
    gap(): idle cycles between frames; intra_gap(): idle cycles between beats of a frame
    (the async FIFO in front can leave holes)."""
    for f in frames:
        data, nb = f["data"], n_beats(f)
        for i in range(nb):
            chunk = data[i * 8:(i + 1) * 8]
            last = i == nb - 1
            user = (f["kind"] == "bad_last" and last) or (f["kind"] == "bad_mid" and i == f["bad_beat"])
            dut.s_axis_tdata.value = int.from_bytes(chunk.ljust(8, b"\0"), "little")
            dut.s_axis_tkeep.value = (1 << len(chunk)) - 1
            dut.s_axis_tlast.value = int(last)
            dut.s_axis_tuser.value = int(user)
            dut.s_axis_tvalid.value = 1
            await RisingEdge(dut.tx_clk)
            g = 0 if last else intra_gap()
            if g:
                dut.s_axis_tvalid.value = 0
                await ClockCycles(dut.tx_clk, g)
        dut.s_axis_tvalid.value = 0
        dut.s_axis_tlast.value = 0
        dut.s_axis_tuser.value = 0
        g = gap()
        if g:
            await ClockCycles(dut.tx_clk, g)


# --------------------------------------------------------------------- monitors
async def monitor(dut, errors, stats):
    held = None
    in_frame_out = False
    while True:
        await RisingEdge(dut.tx_clk)
        await ReadOnly()
        if int(dut.tx_rst.value):
            continue
        t = cocotb.utils.get_sim_time("ns")
        # input side: frames whose tlast is accepted on the coming edge
        s_hs = int(dut.s_axis_tvalid.value) and int(dut.s_axis_tready.value)
        if not int(dut.s_axis_tready.value):
            errors.append(f"{t} ns: s_axis_tready went low (must always accept)")
        # output side
        v, r = int(dut.m_axis_tvalid.value), int(dut.m_axis_tready.value)
        snap = None
        if v:
            snap = (dut.m_axis_tdata.value.to_unsigned(), dut.m_axis_tkeep.value.to_unsigned(),
                    int(dut.m_axis_tlast.value))
            keep, last = snap[1], snap[2]
            if keep == 0 or keep & (keep + 1):
                errors.append(f"{t} ns: non-contiguous tkeep {keep:08b}")
            elif not last and keep != 0xFF:
                errors.append(f"{t} ns: non-last beat with partial tkeep {keep:08b}")
        if held is not None and snap != held:
            errors.append(f"{t} ns: output changed or tvalid dropped while stalled")
        held = snap if (v and not r) else None
        if in_frame_out and not v:
            errors.append(f"{t} ns: gap inside an output frame (whole frame should already be stored)")
        if v and r:
            if not in_frame_out:                                   # first beat of a frame
                stats["started_out"] += 1
                if stats["started_out"] > stats["done_in"]:
                    errors.append(f"{t} ns: output frame #{stats['started_out']} started before "
                                  f"its tlast was received (only {stats['done_in']} frames finished)")
            in_frame_out = not snap[2]
        if s_hs and int(dut.s_axis_tlast.value):
            stats["done_in"] += 1


# --------------------------------------------------------------------- setup / checks
async def setup(dut, seed):
    random.seed(seed)
    for s in ("s_axis_tvalid", "s_axis_tlast", "s_axis_tuser", "s_axis_tdata", "s_axis_tkeep"):
        getattr(dut, s).value = 0
    cocotb.start_soon(Clock(dut.tx_clk, CLK_NS, unit="ns").start())
    sink = AxiStreamSink(AxiStreamBus.from_prefix(dut, "m_axis"), dut.tx_clk, dut.tx_rst)
    errors, stats = [], {"started_out": 0, "done_in": 0}
    dut.tx_rst.value = 1
    cocotb.start_soon(monitor(dut, errors, stats))      # start before traffic so no beat is missed
    await ClockCycles(dut.tx_clk, 5)
    dut.tx_rst.value = 0
    await ClockCycles(dut.tx_clk, 2)
    return sink, errors, stats


async def drain(dut, sink, cycles=3000):
    sink.set_pause_generator(itertools.cycle([0]))
    await ClockCycles(dut.tx_clk, cycles)
    out = []
    while not sink.empty():
        out.append(bytes(sink.recv_nowait().tdata))
    return out


def check(dut, tag, sent, received, errors, lossless, base_drops=0):
    assert not errors, f"[{tag}] {errors[0]} (+{len(errors) - 1} more)"
    j = 0
    for k, got in enumerate(received):
        start = j
        while j < len(sent) and not (eligible(sent[j]) and sent[j]["data"] == got):
            j += 1
        assert j < len(sent), (f"[{tag}] output frame {k} ({len(got)} B) is not an intact copy of any later "
                               f"deliverable frame from #{start} on -> corrupted, partial, bad/giant leaked, or reordered")
        if lossless:
            skipped = [i for i in range(start, j) if eligible(sent[i])]
            assert not skipped, f"[{tag}] good frame(s) {skipped} were dropped on a path that should be lossless"
        j += 1
    if lossless:
        missing = [i for i in range(j, len(sent)) if eligible(sent[i])]
        assert not missing, f"[{tag}] good frame(s) {missing[:5]}... never came out"
    drops = dut.drop_cnt.value.to_unsigned() - base_drops
    assert len(received) + drops == len(sent), (
        f"[{tag}] {len(sent)} frames in, {len(received)} out + {drops} counted drops "
        f"= {len(received) + drops} -> a frame was lost without being counted (or counted twice)")
    kinds = {}
    for f in sent:
        key = "giant" if f["kind"] == "good" and not eligible(f) else f["kind"]
        kinds[key] = kinds.get(key, 0) + 1
    dut._log.info(f"PASS [{tag}]: sent {len(sent)} {kinds} -> delivered {len(received)}, dropped {drops}")
    return drops


# --------------------------------------------------------------------- tests
@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_good_back_to_back(dut):
    """Good frames of every size, no gaps at all, core always ready: all must pass, in order."""
    sink, errors, stats = await setup(dut, seed=1)
    sent = [frame(n) for n in list(range(1, 25)) + [63, 64, 65, 1513, 1514, 1519, 1520]]
    sent += [frame(random.randint(1, 1520)) for _ in range(150)]
    await drive(dut, sent)
    check(dut, "back-to-back", sent, await drain(dut, sink), errors, lossless=True)


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_single_beat_frames(dut):
    """1-beat frames every cycle: commit and read-out must keep up beat for beat."""
    sink, errors, stats = await setup(dut, seed=2)
    sent = [frame(random.randint(1, 8)) for _ in range(500)]
    await drive(dut, sent)
    check(dut, "1-beat", sent, await drain(dut, sink), errors, lossless=True)


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_bad_frames(dut):
    """tuser on tlast (bad FCS) and tuser mid-frame: never delivered; neighbours unaffected."""
    sink, errors, stats = await setup(dut, seed=3)
    sent = []
    for _ in range(120):
        r = random.random()
        n = random.randint(17, 1520)
        if r < 0.3:
            sent.append(frame(n, "bad_last"))
        elif r < 0.5:
            sent.append(frame(n, "bad_mid", bad_beat=random.randrange(1, (n + 7) // 8 - 1)))
        else:
            sent.append(frame(n))
    sent.append(frame(8, "bad_last"))                       # 1-beat bad frame (tuser and tlast together)
    sent.append(frame(100))
    await drive(dut, sent, gap=lambda: random.choice([0, 0, 3]))
    check(dut, "bad frames", sent, await drain(dut, sink), errors, lossless=True)


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_giants(dut):
    """190 beats passes, 191+ is dropped -- and the frame right after a giant still passes."""
    sink, errors, stats = await setup(dut, seed=4)
    sent = []
    for n in (1512, 1513, 1520, 1521, 1528, 1529, 2000, 3800, 9000):
        sent += [frame(n), frame(random.randint(1, 200))]
    await drive(dut, sent)
    check(dut, "giants", sent, await drain(dut, sink), errors, lossless=True)


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_overflow_then_recover(dut):
    """Core stalls completely while big frames pour in: frames that don't fit vanish whole,
    the ones that did fit come out intact. Then the core wakes up and nothing is lost."""
    sink, errors, stats = await setup(dut, seed=5)
    sink.set_pause_generator(itertools.cycle([1]))            # core asleep
    sent = [frame(random.randint(900, 1520)) for _ in range(20)]
    await drive(dut, sent, gap=lambda: 20)
    got = await drain(dut, sink)
    drops = check(dut, "overflow", sent, got, errors, lossless=False)
    assert drops > 0, "[overflow] nothing dropped -> the full path was never exercised"
    assert len(got) >= 2, f"[overflow] only {len(got)} frame(s) kept; 512 entries should hold 2+ max frames"

    sent2 = [frame(random.randint(1, 1520)) for _ in range(40)]
    await drive(dut, sent2, gap=lambda: 20)
    check(dut, "recovery", sent2, await drain(dut, sink), errors, lossless=True, base_drops=drops)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_random_stress(dut):
    """Everything mixed: good/bad/giant frames, holes in the input, a randomly stalling core."""
    sink, errors, stats = await setup(dut, seed=6)

    def bursty():
        while True:                                            # core: ready in bursts, stalls in bursts
            yield from [0] * random.randint(1, 300)
            yield from [1] * random.randint(1, 400)

    sink.set_pause_generator(bursty())
    sent = [random_frame() for _ in range(400)]
    await drive(dut, sent, gap=lambda: random.randint(0, 30),
                intra_gap=lambda: random.choice([0] * 9 + [random.randint(1, 4)]))
    drops = check(dut, "stress", sent, await drain(dut, sink, cycles=6000), errors, lossless=False)
    assert drops > sum(not eligible(f) for f in sent), "[stress] no overflow drops -- raise the pressure"