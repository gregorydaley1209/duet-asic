# Chip-level tests. GATES=yes runs them on the gate-level netlist (needs PDK_ROOT).
SIM=icarus
TOPLEVEL_LANG=verilog
SRC=$(CURDIR)/../src
COMPILE_ARGS+=-g2012 -DFUNCTIONAL
SRAM=$(CURDIR)/sram_model/RM_IHPSG13_1P_core_behavioral_bm_bist.v $(CURDIR)/sram_model/RM_IHPSG13_1P_256x32_c2_bm_bist.v
ifneq ($(GATES),yes)
SIM_BUILD=sim_build/rtl
VERILOG_SOURCES=$(SRAM) $(SRC)/duet_mem.sv $(SRC)/duet_fifo.sv $(SRC)/duet_host.sv $(SRC)/duet_engine.sv $(SRC)/project.sv $(CURDIR)/tb.sv
else
SIM_BUILD=sim_build/gl
PDK?=ihp-sg13cmos5l
COMPILE_ARGS+=-DGL_TEST -DSIM
C=$(patsubst ihp-%,%,$(PDK))
L=$(PDK_ROOT)/$(PDK)/libs.ref
VERILOG_SOURCES=$(SRAM) $(wildcard $(L)/$(C)_stdcell/verilog/$(C)_udp.v) $(L)/$(C)_stdcell/verilog/$(C)_stdcell.v $(CURDIR)/gate_level_netlist.v $(CURDIR)/tb.sv
endif
TOPLEVEL=tb
COCOTB_TEST_MODULES=test
export PYTHONPATH:=$(CURDIR)/../sw:$(CURDIR):$(PYTHONPATH)
include $(shell cocotb-config --makefiles)/Makefile.sim
