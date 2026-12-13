#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"

NETLIST=${1:-Mini_project_tb.spice}
RESULTS=AC_PVT_RESULTS

mkdir -p "$RESULTS"

if [[ ! -f "$NETLIST" ]]; then
    echo "ERROR: Netlist not found"
    exit 1
fi

if ! grep -Eq '^[[:space:]]*echo[[:space:]]+AC_STABILITY_DATA_END[[:space:]]*$' "$NETLIST"; then
    echo "ERROR: AC completion marker missing"
    exit 1
fi

if [[ $(grep -Eic '^[[:space:]]*\.control[[:space:]]*$' "$NETLIST") -ne 1 ]]; then
    echo "ERROR: Enable only AC_Stability control block"
    exit 1
fi

run_corner() {

    local name=$1
    local process=$2
    local vdd=$3
    local temp=$4
    local vcm=$5
    local vb=$6

    local deck="$RESULTS/$name.spice"
    local log="$RESULTS/$name.txt"
    local bode="$RESULTS/${name}_bode.dat"

    # Remove old results for this corner

    rm -f "$log" "$bode"

    # Generate corner-specific netlist

    sed -E \
      -e "s/^([.]lib[[:space:]].*sky130[.]lib[.]spice[[:space:]]+)(tt|ss|ff|sf|fs)[[:space:]]*$/\1${process}/I" \
      -e "s/^[.]param[[:space:]]+VDDVAL=.*/.param VDDVAL=${vdd}/I" \
      -e "s/^[.]param[[:space:]]+VCM=.*/.param VCM=${vcm}/I" \
      -e "s/^[.]param[[:space:]]+VB=.*/.param VB=${vb}/I" \
      -e '/^[[:space:]]*[.]temp[[:space:]]/Id' \
      -e "/^[.]lib[[:space:]].*sky130[.]lib[.]spice[[:space:]]/I a .temp ${temp}" \
      -e '/^[[:space:]]*plot[[:space:]]/Id' \
      -e "s|^[[:space:]]*wrdata[[:space:]]+ac_bode[.]dat|wrdata ${bode}|I" \
      -e '/^[[:space:]]*echo[[:space:]]+AC_STABILITY_DATA_END[[:space:]]*$/I a quit' \
      "$NETLIST" > "$deck"

    # Validate corner settings

    grep -Eiq "^[.]lib .*sky130[.]lib[.]spice[[:space:]]+${process}$" "$deck" ||
        { echo "ERROR: Process replacement failed"; return 1; }

    grep -Fxq ".param VDDVAL=$vdd" "$deck" ||
        { echo "ERROR: VDD replacement failed"; return 1; }

    grep -Fxq ".param VCM=$vcm" "$deck" ||
        { echo "ERROR: VCM replacement failed"; return 1; }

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

    if ! ngspice -b "$deck" > "$log" 2>&1; then
        echo "ERROR: Simulation failed"
        tail -20 "$log"
        return 1
    fi

    grep -Eq '^AC_STABILITY_DATA_END[[:space:]]*$' "$log" ||
        { echo "ERROR: Incomplete simulation"; tail -20 "$log"; return 1; }

    # Catch errors that ngspice does not turn into a non-zero exit code

    if grep -Ei 'no such vector|unknown subckt|Error on line|fatal' "$log"; then
        echo "ERROR: problems found in $log"
        return 1
    fi

    if [[ ! -s "$bode" ]]; then
        echo "ERROR: Bode data not generated"
        return 1
    fi

    echo "$name AC simulation completed"
    echo
}

#          name process  VDD  temp  VCM   VB
# VB = VDD - 0.675 V keeps the PMOS tail Vsg the same at every supply.
run_corner TT tt 1.80   27 0.60 1.125
run_corner SS ss 1.62  -40 0.60 0.945
run_corner FF ff 1.98  125 0.60 1.305

python3 ac_pvt_report.py

echo "====================================="
echo "All AC PVT simulations completed"
echo "====================================="
