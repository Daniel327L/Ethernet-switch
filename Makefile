TOPLEVEL_LANG = verilog
SIM          ?= verilator

# RTL (list dependencies/packages BEFORE width_up if it has any)
VERILOG_SOURCES += $(PWD)/src/width_up.sv

TOPLEVEL = width_up
MODULE   = tb_width_up

# the test lives in test/, so put it on the import path
export PYTHONPATH := $(PWD)/test:$(PYTHONPATH)

EXTRA_ARGS += --timescale 1ns/1ps

WAVES ?= 0
ifeq ($(WAVES),1)
    EXTRA_ARGS += --trace --trace-structs
endif

include $(shell cocotb-config --makefiles)/Makefile.sim

.PHONY: test waves
test: sim

waves:
	$(MAKE) WAVES=1 sim
	gtkwave dump.vcd &