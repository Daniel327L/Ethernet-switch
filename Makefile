# Usage:
#   make test-width_up        run test/tb_width_up.py on src/width_up.sv
#   make test-async_FIFO      run test/tb_async_FIFO.py on src/async_FIFO.sv
#   make waves-async_FIFO     same with tracing, then open GTKWave
#   make -k test-all          every test/tb_*.py (-k = keep going after a failure)
#   make DUT=async_FIFO       plain form (default DUT below)

TOPLEVEL_LANG = verilog
SIM          ?= verilator

DUT  ?= width_up
DUTS := $(patsubst test/tb_%.py,%,$(wildcard test/tb_*.py))

# Extra RTL a DUT needs, compiled BEFORE it (packages first). Example for later:
# DEPS_switch_top = width_up async_FIFO

# accepts .sv or .SV
VERILOG_SOURCES += $(foreach m,$(DEPS_$(DUT)) $(DUT),\
                     $(firstword $(wildcard $(PWD)/src/$(m).sv $(PWD)/src/$(m).SV)))

TOPLEVEL = $(DUT)
MODULE   = tb_$(DUT)
export PYTHONPATH := $(PWD)/test:$(PYTHONPATH)

EXTRA_ARGS += --timescale 1ns/1ps

WAVES ?= 0
ifeq ($(WAVES),1)
    EXTRA_ARGS += --trace --trace-structs
endif

# separate build dir per DUT (and per traced build) so switching never reuses a stale model
SIM_BUILD           = sim_build/$(DUT)$(if $(filter 1,$(WAVES)),_waves)
COCOTB_RESULTS_FILE = results_$(DUT).xml

include $(shell cocotb-config --makefiles)/Makefile.sim

.PHONY: test test-all waves clean-all
test: sim

test-%:
	$(MAKE) --no-print-directory DUT=$* sim

test-all: $(addprefix test-,$(DUTS))

# the leading "-" lets the waves still open when the test fails (which is when you want them)
waves-%:
	-$(MAKE) --no-print-directory DUT=$* WAVES=1 sim
	mv -f dump.vcd $*.vcd
	gtkwave $*.vcd &

waves: waves-$(DUT)

clean-all:
	rm -rf sim_build results_*.xml *.vcd