import test from "node:test";
import assert from "node:assert/strict";
import { CyberParliament } from "./index.js";

const head = "a".repeat(40);
const packet = {schema:"ledger-feedback-v1", head, cycle:2, status_sha256:"b".repeat(64),
    failures:1, lanes:["qa"], state:"FAILED", runtime_dispatch:false,
    financial_posting:false, production_ready:false};
const core = new CyberParliament();
const route = changes => core.routeLedgerFeedback({...packet,...changes}, head, 2);

test("bounded repair and independent review", () => {
    assert.ok(route({}).route.includes("BINARY_FIX"));
    assert.equal(route({failures:4}).route.at(-1), "MANUAL_REVIEW");
    const pass = route({failures:0, lanes:[], state:"TESTED"});
    assert.ok(pass.route.includes("SAFETY"));
    assert.equal(pass.approved, false);
    assert.equal(pass.dispatch, false);
});
test("reject stale, unsafe and inconsistent evidence", () => {
    for (const bad of [{head:"f".repeat(40)}, {cycle:1}, {failures:5}, {lanes:[]},
        {lanes:["shell"]}, {runtime_dispatch:true}, {state:"TESTED"}, {command:"x"}])
        assert.throws(() => route(bad));
});
test("respect Parliament blocks", () => {
    const blocked = new CyberParliament();
    blocked.blockParliament();
    assert.throws(() => blocked.routeLedgerFeedback(packet, head, 2));
});
