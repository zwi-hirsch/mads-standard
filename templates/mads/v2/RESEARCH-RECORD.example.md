# Research Record — <feature-id>
Status: RESEARCH_REQUIRED | RESEARCH_READY | RESEARCH_REVIEWED | READY_FOR_IMPLEMENTATION | BLOCKED_RESEARCH | NOT_APPLICABLE
Feature ID / ORDER:
Date and author:
Source HEAD / TREE / lock:
Requirements, acceptance criteria and constraints:
Existing project capability and reuse:
## Sources actually consulted
| Date | URL | release/commit/publication ID | finding / uncertainty |
|---|---|---|---|
## Alternatives (normally 2–3)
| Approach | compatibility / maintenance | security / license / provenance | footprint / performance / failure and recovery | disposition |
|---|---|---|---|---|
Include reuse/no dependency where feasible; justify fewer alternatives.
## Selected approach
Rationale / rejected alternatives / supported stable version / known risks:
Dependency and lockfile plan / integrity and lifecycle scripts / transitive audit / rollback:
Prototype or focused validation (actual commands, RC and evidence; NOT_RUN if absent):
Owner or delegated review identity / decision commit / independent high-risk review:
Applicable source pin / revalidation trigger:
ORDER / queue / PR / REPORT references:
No research record alone grants source, host, installation or production authority. No fabricated evidence. Respect intake-only freeze.


## Executable reference contract (JSON, UTF-8)

The Markdown is for humans. Keep the corresponding machine record and decision in separate immutable Git objects; record pin is {"commit":"<40-hex>","path":"planning/research/F1.json","blob":"<40-hex>"}. Every path is a canonical relative regular 100644 Git blob. The reference v1 supports SHA-1 Git repositories only; other object formats must fail closed until supported. No mutable worktree reads are used for those records.

Record schema mads.research.record.v1: task, head, tree, author, risk (NORMAL/HIGH), locks (path -> Git blob map), date (ISO calendar date), requirements, acceptance, constraints, reuse, rationale, dependency_plan, validation (nonempty text), sources (at least two distinct HTTPS URLs, each with date, revision, finding), alternatives (list of unique id and assessment), selected (one id), single_reason if just one feasible approach. Document versions, provenance, licensing, advisories, constraints and test evidence within assessments and dependency_plan; no machine claim that narrative is true.

Review schema mads.research.review.v1: task, head, tree, kind, risk, author, reviewer, reason, date, verdict, record (exact pin or null for approved narrow fix/recovery). HIGH additionally requires a distinct authorized independent_reviewer and validation_verdict PASS. Both real decisions/evidence must be independently authenticated before the protected anchor is made; the names alone are not proof.

Protected anchor schema mads.research.anchor.v1: task, head, tree, author, risk, kind (FEATURE, APPROVED_IMPLEMENTATION, NARROW_FIX, RECOVERY), stop (boolean), mode (NORMAL or INTAKE_ONLY), exception_task (null or exact human-approved task ID), max_age_days (1..365), reviewers (authorized identities for this task), locks (actual Git blob map, empty only when independently confirmed no relevant lock), record (pin/null), review (pin). Anchor SHA-256 is provided outside evaluated writer control. For approved narrow fixes/recovery, record=null and review verdict NOT_APPLICABLE; HIGH cannot bypass research.

Run from a trusted isolated checkout with a separately pinned verifier:

    python3 scripts/mads_research_gate.py --repo /trusted/project --anchor /protected/F1.json --expected-anchor-sha256 APPROVED_DIGEST --task F1 --head EXACT_HEAD

RC 0 means READY_FOR_IMPLEMENTATION or authorized NOT_APPLICABLE, RC 2 means BLOCKED_RESEARCH. All other nonzero exits, timeout, malformed/absent output or mismatching returned task/head must also block. No scheduler may trust an agent-supplied digest, anchor, reviewer list, task classification, source HEAD, clock or lock map. The project adapter derives them from actual authorized current ORDER, source ref, STOP, lease, owner decisions and independently authenticated review; complete scope/freshness and no competing writer remain separate requirements. Recheck before first source write and on ref/authority/risk/security changes. Prevent replay by independently obtaining current protected policy on each scheduling/admission transaction. NEVER treat this reference as installed enforcement, actor authentication, automatic research, dependency installation or production approval.

For the pilot, create real temporary Git records/review/lock, verify RC 0, then alter each exact pin or protected input and assert denial; separately test direct-write and scheduler bypasses, stop/lease drift and replay against actual project adapters. Review the source and run the independent suite on the final exact candidate; publish raw RC/logs and receipts in the adopting project's permitted private Git channel.


## Reference queue admission transaction

The trusted launcher independently projects the current authenticated ORDER, queue, role status, lease, STOP, source and research review into a protected canonical bare repository ref. Its regular file admission/research-policy.json uses schema mads.research.admission.v1: project, issued_at, expires_at (timezone-aware, <=15 min), stop, mode, exception_task, role, epoch, lease_active, lease_expires, order, queue, guards (complete independently established protected ref -> commit map including STOP and lease plus all applicable order/queue/status refs), source_ref, head, locks, tasks. Each task has id, state, order, role, kind, risk, depends_on and research (the complete protected anchor described above). The current policy_ref and source_ref must be distinct; all guarded refs must be direct canonical branch refs. The launcher—not the task author—supplies the independently approved current policy blob and SHA-256.

    python3 scripts/mads_research_admission.py --repo /trusted/canonical.git --policy-ref refs/heads/protected/research --policy-blob EXACT_BLOB --expected-sha256 APPROVED_DIGEST --task F1 --role dev

The module checks current ref tips, lease/time, READY dependencies, exact ORDER and role, research and policy consistency. It atomically verifies guarded ref tips while creating a unique receipt ref under refs/heads/mads-research-admission/; its identity binds project, order, task, role, epoch and source HEAD. Repetition of that identity fails. The receipt points to the exact protected policy commit; it is not a source-write capability. Only RC0 with exact expected output and subsequent live checks may be consumed by the canonical source writer. All other exits and ambiguous postcommit results block; reconcile existing receipt by trusted readback, do not delete or silently replay. Changes to source, authority, policy or security require new review and a current trusted transaction.

Deployment MUST independently establish full guard set completeness, actual authenticated task classification and reviewer authority, protected receipt namespace and direct-only refs, isolation and Git configuration, trusted clock and launcher, canonical writer enforcement and task consumption/recovery. Test raw writes and all bypass paths separately; an agent-writable policy/digest, concurrent raw ref-file mutation, unguarded writer or self-approved projection defeats the trust model. This is an executable reference, not a claim of installed enforcement. A synthetic admission receipt explicitly reports source_write_authorized=false. Existing intake/lease/STOP and project-specific restrictions are not weakened.


## Reference canonical source publication

Each task that uses the writer adds write_paths: a nonempty unique list of exact literal relative file paths, independently derived by the trusted launcher from the intersection of role, current lease, ORDER, task and project policy. No globs, directory wildcards, path traversal, governance paths, symlinks or submodules in this reference. The candidate must be a single commit with the admitted source HEAD as its sole parent, a nonempty diff entirely within write_paths, and regular Git file modes. The reference accepts only agent/ and owner/ source branch namespaces; neither is authority by itself.

    python3 scripts/mads_research_writer.py --repo /trusted/canonical.git --policy-ref refs/heads/protected/research --policy-blob EXACT_BLOB --expected-sha256 APPROVED_DIGEST --task F1 --role dev --candidate EXACT_CANDIDATE

The trusted authenticated launcher submits the candidate object and expected current policy digest, not an agent-controlled policy. The writer revalidates the entire admission, reads the exact direct receipt ref, checks source scope, prepares an atomic Git transaction locking the policy/source/guard/receipt refs, rechecks directness and expiry, and commits source update plus a unique consumed receipt ref. Both refs bind the candidate. A repeated or conflicting receipt consumption fails, even if a privileged test rolls the source branch back. On any missing/malformed output, nonzero exit, timeout or ambiguous postcommit, stop and reconcile actual source and consumed refs; never delete receipts, silently replay or infer success.

This is a POSIX reference writer, not a GitHub API proxy, Gitea installation, identity proof or pre-receive hook. Actual deployment must prevent direct branch writes, raw ref mutation, receipt deletion, policy/digest substitution and alternate credential bypass; independently authenticate role and candidate, protect repository/configuration and trusted launcher, prove guard completeness and lease/ORDER/source policy acquisition, and exercise actual source publication and bypass tests. The writer does not forbid writing local scratch code; it guards canonical publication through this path. Do not claim global enforcement while other writable paths remain. Keep existing project merge, production, host, STOP and scope controls separate.


## Isolated canonical receive boundary pilot

The reference boundary in scripts/mads_research_boundary.py uses a deny-all pre-receive hook on a dedicated canonical bare repository, a separate untrusted submission workspace, and trusted import of an independently pinned Git bundle with exactly refs/heads/submission. The importer freezes bytes, checks SHA-256 and candidate OID, verifies the bundle and imports objects with no ref update, no FETCH_HEAD and no tag following. Only the existing Research Writer publishes the scoped candidate after admission. The 64 MiB bundle input limit is a reference bound, not a pack expansion/resource guarantee. An isolated trusted launcher must authenticate the submitting role and digest and sandbox the Git object parser. The hook cannot stop same-UID update-ref or API/host administrators: actual deployment requires separate protected identity, filesystem/config/hook/ref permissions, exclusive trusted write path and deny-by-default mirror and API writes. Test positive end-to-end publication and direct push, multi-ref push, raw unprivileged write, hook/config drift, wrong bundle hash/ref and same-UID counterexample. No existing production hook may be installed or replaced by this reference without a separately authorized migration; existing source and governance mailboxes must remain usable. See official Git githooks, git-receive-pack and git-fetch documentation. A synthetic pass is not proof that real GitHub/Gitea permissions are isolated.
