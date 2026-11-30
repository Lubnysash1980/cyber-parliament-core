import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import { sha256, doubleSha256, Seal } from "../seal.js";
import { CyberParliament } from "../parliament.js";

test("sha256 hashes string bytes using the standard SHA-256 digest", () => {
    assert.equal(
        sha256("abc"),
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    );
});

test("doubleSha256 hashes the first digest bytes, not a JSON Buffer wrapper", () => {
    assert.equal(
        doubleSha256("abc"),
        "4f8b42c22dd3729b519ba6f68d2da7cc5b2d606d05daed5ad5128cc03e6c6358",
    );
});

test("object hashing is independent of object key insertion order", () => {
    assert.equal(sha256({ b: 2, a: 1 }), sha256({ a: 1, b: 2 }));
});

test("Seal signs and verifies payloads and rejects tampering", () => {
    const seal = new Seal();
    const signed = seal.sign({ action: "test", value: 7 });

    assert.equal(seal.verify(signed), true);
    assert.equal(seal.verify({ ...signed, data: { action: "changed" } }), false);
});

test("blocked Seal refuses to sign until explicitly unblocked", () => {
    const seal = new Seal();
    seal.block();
    assert.throws(() => seal.sign({ action: "test" }), /Seal blocked/);

    seal.unblock();
    assert.doesNotThrow(() => seal.sign({ action: "test" }));
});

test("CyberParliament deep-merges time deviation settings", () => {
    const parliament = new CyberParliament({
        biasFile: path.join(os.tmpdir(), `cybra-bias-${process.pid}-merge.json`),
        timeDeviation: { enabled: true },
    });

    assert.deepEqual(parliament.c.timeDeviation, {
        enabled: true,
        nightFactor: 0.8,
        dayFactor: 1.2,
    });
});

test("CyberParliament processes input, persists bias, and records history", () => {
    const directory = fs.mkdtempSync(path.join(os.tmpdir(), "cybra-parliament-"));
    const biasFile = path.join(directory, "bias.json");

    try {
        const parliament = new CyberParliament({ biasFile });
        const result = parliament.process(10, 13);

        assert.equal(result.levels.length, 7);
        assert.ok(Number.isFinite(result.output));
        assert.equal(parliament.getStatus().historyLength, 1);
        assert.equal(fs.existsSync(biasFile), true);
        assert.equal(parliament.getStatus().parliamentBlocked, false);
    } finally {
        fs.rmSync(directory, { recursive: true, force: true });
    }
});

test("CyberParliament rejects non-finite input and invalid hour", () => {
    const directory = fs.mkdtempSync(path.join(os.tmpdir(), "cybra-parliament-"));
    const parliament = new CyberParliament({ biasFile: path.join(directory, "bias.json") });

    try {
        assert.throws(() => parliament.process(Number.NaN), /finite number/);
        assert.throws(() => parliament.process(1, 24), /Hour must be/);
    } finally {
        fs.rmSync(directory, { recursive: true, force: true });
    }
});

test("a blocked Parliament refuses subsequent processing", () => {
    const directory = fs.mkdtempSync(path.join(os.tmpdir(), "cybra-parliament-"));
    const parliament = new CyberParliament({ biasFile: path.join(directory, "bias.json") });

    try {
        parliament.blockParliament();
        assert.throws(() => parliament.process(1), /Parliament blocked/);
    } finally {
        fs.rmSync(directory, { recursive: true, force: true });
    }
});

test("a blocked Seal is not silently unblocked by Parliament processing", () => {
    const directory = fs.mkdtempSync(path.join(os.tmpdir(), "cybra-parliament-"));
    const parliament = new CyberParliament({ biasFile: path.join(directory, "bias.json") });

    try {
        parliament.blockSeal();
        assert.throws(() => parliament.process(1), /Seal blocked/);
        assert.equal(parliament.getStatus().sealBlocked, true);
    } finally {
        fs.rmSync(directory, { recursive: true, force: true });
    }
});
