import { CyberParliament } from "./index.js";

try {
    const chunks = [];
    let size = 0;
    for await (const chunk of process.stdin) {
        size += chunk.length;
        if (size > 4096) throw new Error("oversize");
        chunks.push(chunk);
    }
    const packet = JSON.parse(Buffer.concat(chunks).toString("utf8"));
    const result = new CyberParliament().routeLedgerFeedback(packet, process.argv[2], Number(process.argv[3]));
    console.log(JSON.stringify(result));
} catch {
    console.error("Ledger feedback blocked");
    process.exitCode = 2;
}
