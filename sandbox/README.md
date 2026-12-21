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

## One-shot request/response (offline)

Run from the candidate checkout root, using a new temporary private directory. This exercises the fixed health operation through local stdin/stdout. It is not an Android connector or a live PM2 launch.

```sh
head="$(git rev-parse HEAD)"
state="$(mktemp -d)"
python3 - "$head" <<'PY' > "$state/request.json"
import json, sys, time, uuid
print(json.dumps(dict(task_id=uuid.uuid4().hex, correlation_id=uuid.uuid4().hex,
    operation="health_check", head_sha=sys.argv[1],
    mapping_sha="a41e8ae1de4cfaccf62776e59fffe50c5e78a021",
    expires_at=int(time.time())+300)))
PY
python3 sandbox/offline_response.py --state-dir "$state" --expected-head "$head" < "$state/request.json"
# Retry with the exact saved request: same ACK/result, no duplicate.
python3 sandbox/offline_response.py --state-dir "$state" --expected-head "$head" < "$state/request.json"
(cd sandbox && python3 -m unittest -v)
```

Exit 0 means TESTED for the offline health operation only; exit 2 means BLOCKED. Response includes ACK and result if available, matching task and correlation IDs, request and evidence hashes, and exact reason code. A conflicting reuse of a task/correlation ID is rejected. A queued request resumed after expiry is blocked. JSON is bounded to 4096 bytes and duplicate keys are rejected. Head comparison does not attest to the actual checkout. No authenticated device identity or plugin dispatch is inferred.

The Android/PM2 protocol could not be established from available repository documentation. Do not wire this candidate into existing live workers. P03/P12 must verify the real interface and authorized runner; IT/OPS/Safety/QA must review; external test evidence must be linked separately.
