# Cyber Parliament Core

Node.js ES module providing the `CyberParliament` processing class and SHA-256 seal utilities.

## Install

```bash
npm ci
```

## Test

```bash
npm test
```

The test suite covers SHA-256 and double-SHA-256 byte handling, seal verification and blocking, parliament configuration, and state persistence.

## Ledger feedback v1

Use `node ledger-route.js "$HEAD_SHA" "$CYCLE" < feedback.json` or
`new CyberParliament().routeLedgerFeedback(packet, expectedHead, expectedCycle)`.
Supply the expected source revision and cycle independently. A failed check
routes back to GPT and Parliament for repair planning. After three failed
retries the route requires manual review. Full success requests independent
review only. Status hashes bind data but do not authenticate a sender.
The route is advisory. No model call, build authorization, dispatch or payment.
