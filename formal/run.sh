#!/bin/sh
# agree: roles stay in agreement (one step from an arbitrary shared state, so no depth limit)
# quiet: a monitor never drives (induction)
set -e; cd "$(dirname "$0")/.."; mkdir -p build
Y=${YOSYS:-yowasp-yosys}; S=${SMTBMC:-yowasp-yosys-smtbmc}
smt() { $Y -q -p "read_verilog -sv -formal -DCOVER src/duet_engine.sv formal/$1.sv; prep -top $1 -flatten; async2sync; dffunmap; write_smt2 -wires build/$1.smt2"; }
smt agree
$S -s z3 -t 3 build/agree.smt2
$S -s z3 -t 3 -c build/agree.smt2     # the premises can be met
smt quiet
$S -s z3 -t 6 build/quiet.smt2
$S -s z3 -t 6 -i build/quiet.smt2
