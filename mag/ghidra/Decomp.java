// Decompiles functions named on the command line without whole-program analysis.
// Args: <outdir> <addr>:<toc> [<addr>:<toc> ...]
// r2 (the TOC) is set over each function so TOC loads resolve.
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.program.model.address.*;
import ghidra.program.model.lang.*;
import ghidra.program.model.listing.*;
import java.io.*;
import java.math.BigInteger;

public class Decomp extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        File out = new File(args[0]);
        out.mkdirs();
        Register r2 = currentProgram.getRegister("r2");
        ProgramContext ctx = currentProgram.getProgramContext();
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        for (int i = 1; i < args.length; i++) {
            String[] p = args[i].split(":");
            Address a = toAddr(Long.parseLong(p[0].replace("0x", ""), 16));
            long toc = Long.parseLong(p[1].replace("0x", ""), 16);
            Address end = a.add(0x8000);
            ctx.setValue(r2, a, end, BigInteger.valueOf(toc));
            new DisassembleCommand(a, null, true).applyTo(currentProgram, monitor);
            Function f = getFunctionAt(a);
            if (f == null) f = createFunction(a, "FUN_" + p[0].replace("0x", ""));
            if (f == null) { println("no function at " + a); continue; }
            ctx.setValue(r2, f.getBody().getMinAddress(), f.getBody().getMaxAddress(), BigInteger.valueOf(toc));
            DecompileResults r = di.decompileFunction(f, 300, monitor);
            String c = r.getDecompiledFunction() != null ? r.getDecompiledFunction().getC() : ("// failed: " + r.getErrorMessage());
            try (PrintWriter w = new PrintWriter(new File(out, p[0] + ".c"))) { w.print(c); }
            println("decompiled " + p[0]);
        }
    }
}
