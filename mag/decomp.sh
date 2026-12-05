#!/bin/bash
# Decompiles functions of the decrypted game ELF with Ghidra, headless.
#   decomp.sh <addr>...        writes work/decomp/<addr>.c
# The first run imports the ELF into work/ghidra (about a minute); later runs
# reuse it. No auto-analysis is run: each function is disassembled on demand
# with r2 set to its TOC (from ppc.py), which is what the decompiler needs to
# resolve TOC loads. Set GHIDRA (install dir) and JAVA_HOME (JDK 21+).
set -e
cd "$(dirname "$0")"
GHIDRA=${GHIDRA:-$HOME/tools/ghidra_12.1.4_PUBLIC}
ELF=${ELF:-work/mage_g.elf}
mkdir -p work/ghidra work/decomp
args=()
for a in "$@"; do
  toc=$(python3 -c "import sys; sys.path.insert(0,'.'); from ppc import Elf; print(hex(Elf('$ELF').toc_at($a)))")
  args+=("$a:$toc")
done
if [ ! -d work/ghidra/mag.rep ]; then
  mode=(-import "$ELF" -processor PowerPC:BE:64:64-32addr)
else
  mode=(-process "$(basename "$ELF")")
fi
"$GHIDRA/support/analyzeHeadless" work/ghidra mag "${mode[@]}" -noanalysis \
  -scriptPath ghidra -postScript Decomp.java work/decomp "${args[@]}" 2>&1 | grep -E "Decomp.java>|ERROR|Exception" || true
