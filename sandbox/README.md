# Offline Sandbox intake prototype

Issue #2 / CORE-2-SANDBOX-DISCOVERY. This is a fixed local queue demonstrator, not an OS security sandbox, a network service or an approved Path B runner. It cannot execute supplied commands, payments or arbitrary tasks. It uses Python 3 and SQLite, with no dependencies or network calls. The supplied head SHA is a correlation field, not proof of checkout; receipts are hashed but not authenticated and do not establish an external runtime's identity.

Run from the candidate repository root in an isolated environment:

```sh
cd sandbox
python3 -m unittest -v test_offline_intake
state="$(mktemp -d)"
python3 offline_intake.py --state-dir "$state" submit-health --task-id demo-1 --correlation-id demo-corr-1 --head-sha "$(git rev-parse HEAD)"
python3 offline_intake.py --state-dir "$state" process-one
python3 offline_intake.py --state-dir "$state" receipt --task-id demo-1
python3 offline_intake.py --state-dir "$state" status
```

The isolated queue rejects duplicate IDs, unknown operation/fields, expired requests and mismatched mapping. Queue and record limits are fixed (100 and 1000); once storage reaches the limit, a new explicitly separate test directory is needed. No automated deletion or rollover. Existing PM2/HUB are untouched. No remote transmission, live flag, credential or financial posting. An independent verified runner, exact revision tests, authenticated device receipt, and IT/OPS/Safety/QA review are still required. Ledger stays PENDING.

Mapping: ../mapping/sandbox-offline-candidate.json
