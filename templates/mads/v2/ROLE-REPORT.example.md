---
protocol: project.git-coordination.v2
id: PROJECT-CI-01-REPORT-YYYYMMDD-001
type: REPORT
from: project-ci-01
to: owner
created_utc: "REPLACE_WITH_REAL_UTC"
in_reply_to: PROJECT-OWNER-ORDER-YYYYMMDD-001
role_id: project-ci-01
session_id: "<EXACT_ACTIVE_SESSION>"
lease_epoch: 1
source_head: "<REAL_REMOTE_HEAD>"
source_tree: "<REAL_GIT_TREE>"
lock_sha256: "<LOCK_OR_NULL>"
status: PARTIAL_OR_DONE_AS_EVIDENCED
---
# Actual source implementation report

- **Product behavior implemented**: exact source modules and user-visible functionality; no generic claims.
- **Changed paths / source commits**: explicit SHA and review PR URL.
- **Targeted tests executed**: command, environment/tool version, exit code, raw log SHA, negative tests.
- **Final-tree full regression**: PASS / FAIL / NOT_RUN / BLOCKED and the exact source HEAD.
- **Recovery**: Git bundle bytes physical location, prerequisite, SHA256 and independent restore HEAD/TREE/fsck result.
- **Runtime/product boundary**: SOURCE_COMMITTED / SOURCE_TESTED / MERGED / DEPLOYED and separate production gate. No false promotion.
- **Per-role queue**: PRIMARY DONE/READY/BLOCKED/remaining, RESERVE DONE/READY/BLOCKED/remaining.
- **Canonical Kanban**: DONE, READY, IN_PROGRESS, BLOCKED, BACKLOG, REMAINING, TOTAL; date and immutable owner-accepted source.
- **Source acceptance requests**: exact HEAD/TREE and unresolved contract change requests.
- **Next READY**: 5 or so dependency-safe tasks / explicit blocked remediation with owner and evidence.

## Proactive blocker remediation (§30; required even if no new blockers)
- Newly discovered blockers: stable ID, evidence, category, critical path impact.
- Actual remediation: actions executed, exact proof and non-actions.
- Unresolved: accountable owner/executor, next executable action, dependencies/authority, closure proof/reviewer; escalation if repeated without action.
- Next-gate preflight: VERIFIED/MISSING/UNKNOWN with evidence; actual vs historical/source-only.
- Owner only: decisions/dispatches, approvals needed, independent acceptance, ledger/queue change and DEVELOPMENT INTEGRITY.

## Resumable publication (§31)
- transaction_id, reserved report ID, prior checkpoint, exact remote source and evidence pins; publication stage and verified readback.
- Partial evidence and missing raw RC/logs explicit; recovery/correction links original report/reservation and old session, new actual author/session; reconcile status by valid CAS only.

## Mandatory result intake (§34)
- Frozen snapshot ID, exact source/target/evidence pins, unique work IDs, origin role/epoch, all prior unresolved obligations.
- Actual per-cycle transitions HANDOFF_READY / IMPORTED_TO_PR / INDEPENDENT_QA_PASS / MERGED_TO_MAIN; explicit rejected/superseded dispositions and replacement; pending and missing history, next action/owner.
- Per milestone fixed verified checkpoints previous/current/delta, per-role Git source/test +/- with exact BASE/HEAD, imported-origin attribution, no logs or generated files counted as authored code.
- No new feature/research refill if intake unresolved. Owner closure gate result with independent protected ref/PR/source/QA/merge readback. Coverage is not closure.

## Standing authority and throughput (§36.7)
- Authorization ledger ref; grant/domain/target/validity and actual prerequisites.
- For refusal: exact clause or observed technical blocker, actual RC/log if executed, owner and next action; NOT_RUN if impossible.
- Authoritative CI backend and exact native pin; retired backend separate. Independent READY work continued, aggregate safe capacity and baseline preserved.
