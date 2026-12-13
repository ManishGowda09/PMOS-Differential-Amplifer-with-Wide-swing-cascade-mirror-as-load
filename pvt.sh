#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"

NETLIST=${1:-Mini_project_tb.spice}

mkdir -p PVT_RESULTS

if [[ ! -f "$NETLIST" ]]; then
    echo "ERROR: Netlist not found: $NETLIST"
    exit 1
fi

if ! grep -Eq '^[[:space:]]*echo[[:space:]]+PVT_DATA_END[[:space:]]*$' "$NETLIST"; then
    echo "ERROR: PVT_DATA_END marker missing in netlist"
    exit 1
fi

run_corner() {

    local name=$1
    local process=$2
    local vdd=$3
    local temp=$4
    local vcm=$5
    local vb=$6

    local deck=PVT_RESULTS/$name.spice
    local log=PVT_RESULTS/$name.txt

    # Generate corner-specific netlist

    sed -E \
      -e "s/^([.]lib[[:space:]].*sky130[.]lib[.]spice[[:space:]]+)(tt|ss|ff|sf|fs)[[:space:]]*$/\1${process}/I" \
      -e "s/^[.]param[[:space:]]+VDDVAL=.*/.param VDDVAL=${vdd}/I" \
      -e "s/^[.]param[[:space:]]+VCM=.*/.param VCM=${vcm}/I" \
      -e "s/^[.]param[[:space:]]+VB=.*/.param VB=${vb}/I" \
      -e '/^[[:space:]]*[.]temp[[:space:]]/Id' \
      -e "/^[.]lib[[:space:]].*sky130[.]lib[.]spice[[:space:]]/I a .temp ${temp}" \
      -e '/^[[:space:]]*echo[[:space:]]+PVT_DATA_END[[:space:]]*$/I a quit' \
      "$NETLIST" > "$deck"

    # Validate corner settings

    grep -Eiq "^[.]lib .*sky130[.]lib[.]spice[[:space:]]+${process}$" "$deck" ||
        { echo "ERROR: Process corner replacement failed"; return 1; }

    grep -Fxq ".param VDDVAL=$vdd" "$deck" ||
        { echo "ERROR: VDD replacement failed"; return 1; }

    grep -Fxq ".param VCM=$vcm" "$deck" ||
        { echo "ERROR: VCM replacement failed (is there a '.param VCM=' line?)"; return 1; }

    grep -Fxq ".param VB=$vb" "$deck" ||
        { echo "ERROR: VB replacement failed"; return 1; }

    grep -Fxq ".temp $temp" "$deck" ||
        { echo "ERROR: Temperature replacement failed"; return 1; }

    echo "====================================="
    echo "Simulating $name"
    echo "Process     = $process"
    echo "VDD         = $vdd V"
    echo "Temperature = $temp C"
    echo "VCM         = $vcm V"
    echo "VB (tail)   = $vb V"
    echo "====================================="

    # Run ngspice

    if ! ngspice -b "$deck" > "$log" 2>&1; then
        echo "ERROR: ngspice execution failed"
        tail -20 "$log"
        return 1
    fi

    # Verify simulation completion

    grep -Eq '^PVT_DATA_END[[:space:]]*$' "$log" ||
        { echo "Incomplete: $log"; tail -20 "$log"; return 1; }

    # Catch errors that ngspice does not turn into a non-zero exit code

    if grep -Ei 'no such vector|unknown subckt|Error on line|fatal' "$log"; then
        echo "ERROR: problems found in $log"
        return 1
    fi

    grep -Ei '^(region|margin)m?[0-9]+ *=' "$log" || true

    grep -E '^PVT_(PASS|FAIL)$' "$log" || true

    echo "$name simulation completed"
    echo
}

# PVT corner definitions
#            name process  VDD  temp  VCM   VB
# VB = VDD - 0.675 V keeps the PMOS tail Vsg the same at every supply.
run_corner TT tt 1.80   27 0.24 1.125
run_corner SS ss 1.62  -40 0.24 0.945
run_corner FF ff 1.98  125 0.24 1.305

# Generate HTML and CSV reports

python3 pvt_report.py

echo "All PVT simulations completed"
