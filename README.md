# MADS Standard v2.0

**Portable, Git-native multi-agent software development protocol.** The standard is readable without credentials; individual adopting projects remain isolated and retain their own private Git credentials, code, mailboxes and source approval.

Read [MULTI-AGENT-DEVELOPMENT-SYSTEM.md](MULTI-AGENT-DEVELOPMENT-SYSTEM.md) in full, particularly its normative Sections 18–31.

## Core model

- Owner and qualified specialists **write actual source code and executable tests** in separate leased Git source branches.
- A READ_ONLY technical preflight and scoped `SESSION_START` + second ACK + verified status are one continuous initialization; immediately begin the first real task after verified activation, without probation or another human prompt.
- An independent test/optimization agent tests already authored code and can fix demonstrable bugs or optimize it; it is not the default new-feature author.
- Git coordination is source-bound, with immutable ORDER/ACK/REPORT/STOP, active lease scopes and independently checked source HEAD/TREE/lock.
- Every meaningful source change is committed/pushed and has a separately restored Git bundle before expensive regression. Only the Owner accepts/merges.
- One canonical writable Git authority per project, optionally mirrored across GitHub/Gitea. A source lease never gives production permissions.
- Finite READY queues and a shared deterministic Git Watchdog support work; inactive ordinary chats do not execute autonomously.

## Stable release v2.0.2

The recommended version is [v2.0.2](https://github.com/zwi-hirsch/mads-standard/releases/tag/v2.0.2) (Apache-2.0). It adds mandatory Git-only inter-agent project artifact handoff (Section 27) and retains the one-name Russian project bootstrap from v2.0.1. No source/role/security boundary is weakened.

Download the [ZIP](https://github.com/zwi-hirsch/mads-standard/releases/download/v2.0.2/mads-standard-v2.0.2.zip) and its [SHA-256 checksum](https://github.com/zwi-hirsch/mads-standard/releases/download/v2.0.2/mads-standard-v2.0.2.zip.sha256). Verify the actual ZIP bytes; pin the release version/tag/digest in each adopting project's own Git.

Earlier released [v2.0.1](https://github.com/zwi-hirsch/mads-standard/releases/tag/v2.0.1) and [v2.0.0](https://github.com/zwi-hirsch/mads-standard/releases/tag/v2.0.0) remain immutable. The v2.0.0 ZIP SHA-256 is `d1953b5100adf07743c1423cb42cca52f3b99b323a443b42ded7eaabb6380903`. Public main is mutable; it must not be treated as a pinned release.

## Project onboarding

1. Retrieve one released version/tag/ZIP of this public standard and validate its published SHA-256 manifest.
2. Copy the document and `templates/mads/v2/` into your project's *own* Git source. Commit a local `docs/mads/MADS-VERSION-LOCK.yaml` containing version, published release/tag/SHA256 and adopting project's acceptance source SHA.
3. Use [the Russian Owner bootstrap prompt](templates/mads/v2/NEW-PROJECT-BOOTSTRAP-PROMPT.ru.md) or an equivalent project-local prompt. Your Owner reads local MADS before modifying the project.
4. Complete immediate specialist admission in one initialization transaction and real code PR/pilot. Run G0–G13 and distinguish DOCS_SOURCE_READY from real installed operational features.
5. Update standards only by a reviewed project-local PR to a newer pinned release. Never depend on unpinned upstream main or grant your project Git token to the standards repository.

## Files

- [Main standard](MULTI-AGENT-DEVELOPMENT-SYSTEM.md)
- [Project manifest](templates/mads/v2/PROJECT-MANIFEST.example.yaml)
- [First read-only onboarding](templates/mads/v2/READ-ONLY-ONBOARDING.example.md)
- [Second coding source SESSION_START](templates/mads/v2/SOURCE-SESSION-START.example.md)
- [Source recovery/handoff](templates/mads/v2/SOURCE-HANDOFF.example.yaml)
- [Independent QA handoff](templates/mads/v2/INTEGRATION-HANDOFF.example.md)
- [Truthful progress report](templates/mads/v2/ROLE-REPORT.example.md)
- [Pilot evidence G0–G13](templates/mads/v2/PILOT-ACCEPTANCE.example.md)
- [Start a new project by providing **only its name** (RU)](templates/mads/v2/NEW-PROJECT-BOOTSTRAP-PROMPT.ru.md)

## Scope and release

This repository is a **protocol and templates**, not a CI/Watchdog scheduler or live coding agent. No protected branch, source lease or production permission becomes effective until an adopting project installs and independently tests it.

**License:** Apache License 2.0. See [LICENSE](LICENSE). You may use and modify MADS in private and commercial projects under its terms. Preserve required copyright and licensing notices.

**Maintaining source of truth:** once published, the **mads-standard** repository will be canonical for common MADS versions. Adopting repositories must pin released version+SHA, keep project-specific overlays and never blindly import source histories, customer data or secrets.

## Git-only inter-agent handoff (v2.0.2)

Normative [Section 27](MULTI-AGENT-DEVELOPMENT-SYSTEM.md#27-mandatory-git-only-project-artifact-transport-v202) requires all non-secret inter-agent **project** artifacts and individual UTF-8 source patches to travel through the adopting project's own authorized Git, with exact blob/SHA-256 manifests and remote readback. Chat ZIPs, Library, email and temporary storage are not artifact handoffs. Production keys stay outside Git and require independently approved secret provisioning. **A version bump in source is not a published release until the GitHub release tag, archive, sidecar and verification exist.**

## v2.0.3 candidate — immediate source admission

Section 18 defines no-probation admission with scoped conditional activation and explicit bounded monitoring fallback. This branch is a release candidate; the stable v2.0.2 tag remains immutable until v2.0.3 release assets are verified.


## v2.0.4 candidate — abrupt context recovery

Section 29 enables human-authorized manual chat replacement without an impossible old-session closure ACK; exact Git recovery, Owner STOP, monotonic lease, new ACK/status and scope remain mandatory. See [recovery template](templates/mads/v2/SESSION-RECOVERY.example.md). Not a published release or strong fencing proof.

## v2.0.5 candidate — proactive blocker remediation

Section 30 requires active blocker ownership, anticipatory readiness, timely authority requests and mandatory Owner initialization/milestone reporting. See [blocker ledger template](templates/mads/v2/BLOCKER-LEDGER.example.yaml). This is a source candidate, not a published release; v2.0.3/2.0.4 predecessors remain subject to acceptance.

## v2.0.6 candidate — interrupted REPORT publication

Section 31 requires a resumable Git publication journal, idempotent readback, recovery from orphaned source/evidence, separate recovery/correction reports and status reconciliation. See [publication checkpoint template](templates/mads/v2/REPORT-PUBLICATION.example.yaml). This source candidate includes prior §28–30 changes; stable release publication remains separate.

### v2.0.6 release-ready source

The consolidated source is approved for packaging. The exact v2.0.6 candidate tree passed the canonical Python draft-export and manifest verification workflow (PR #10, run 45605511376). A separate downloadable [verified draft archive](dist/mads-standard-v2.0.6-draft.zip) and [SHA-256](dist/mads-standard-v2.0.6-draft.zip.sha256) were committed in PR #11 using an alternate ZIP_STORED exporter. Neither candidate artifact is the immutable published release. The final non-draft archive must be built and verified from the release-ready source, with the exact tag and release assets checked independently. Stable published version remains v2.0.2 until that verification succeeds.

## v2.0.7 candidate — automatic manual-session succession

The latest published release observed at candidate preparation is v2.0.6. §32 introduces an Owner-delegated, authenticated, atomic succession broker. The [reference implementation](scripts/successor_broker.py), [tests](scripts/test_successor_broker.py) and [installation template](templates/mads/v2/SUCCESSOR-BROKER.example.md) are source candidates only. No installed service or public v2.0.7 release is implied; manual §29 remains the fallback. Older README release notes are historical.

### v2.0.7 candidate integrity gates

The draft adds §33 and portable JSON/ZIP/source/evidence/scope checks. See scripts/mads_verify.py and scripts/check_release.py. Run the negative suite with python3 -m unittest discover -s scripts -p 'test_*.py' -v. The release trust manifest must be independently approved and its SHA-256 pinned outside the assessed writer's control; a locally generated manifest is not an independent trust root. No candidate ZIP or reference broker enables operational authority.

Reference CLI (the checker executable and anchor SHA-256 must be selected by the trusted Owner, not by the evaluated agent):

- Full release ZIP: python3 scripts/mads_verify.py archive --anchor release.trust.json --anchor-sha256 APPROVED_SHA256 --archive release.zip
- Full source: python3 scripts/mads_verify.py source --anchor release.trust.json --anchor-sha256 APPROVED_SHA256 --root verified-source
- Project copy: python3 scripts/mads_verify.py projection --anchor release.trust.json --anchor-sha256 APPROVED_SHA256 --projection projection.json --projection-sha256 APPROVED_PROJECTION_SHA256 --root project
- Evidence: python3 scripts/mads_verify.py evidence --anchor expected-receipt.json --anchor-sha256 APPROVED_EXPECTATION_SHA256 --receipt observed-receipt.json --repo source-checkout --root evidence-directory
- Scope: python3 scripts/mads_verify.py scope --anchor approved-scope.json --anchor-sha256 APPROVED_SCOPE_SHA256 --repo source-checkout

Projection schema mads.release-projection.v1 has release_source_commit and paths (upstream path -> project-local path). Evidence schema mads.evidence-binding.v1 has head, tree, locks_sha256, environment_sha256, inputs_sha256, argv, rc, artifacts_sha256 and schema. The Owner separately approves the expected receipt; execution and actor authenticity are still independent gates. Scope config contains registry, lease, order, task, forbidden (path lists), base and head (full commit IDs). Source scope supports literal canonical paths and directory/** only; unsupported patterns block instead of granting broader rights. The project adapter must independently derive these values from the live admission transaction, validate task kind, STOP/epoch/expiry and enforce protected writes. Use a trusted isolated read-only snapshot, not a concurrently mutable agent checkout.

## v2.0.8 candidate — mandatory result intake

§34 adds immutable historical inventory, four product progression states, intake-first restart and exit gates. See `scripts/intake_history.py`, `scripts/intake_gate.py` and `templates/mads/v2/INTAKE-LEDGER.example.md`. This stacked draft is separate from v2.0.7 review; no release or automatic project upgrade is implied.


## v2.0.9 candidate — Research First §35

Mandatory research before feature coding, an immutable Git-bound record and decision, and a protected independently derived task anchor. See [Research Record and CLI contract](templates/mads/v2/RESEARCH-RECORD.example.md), [reference gate](scripts/mads_research_gate.py), [tests](scripts/test_mads_research_gate.py) and [design research](planning/research/MADS-35.md). Run `python3 -m unittest discover -s scripts -p 'test_*.py' -v`. The module has no third-party Python dependencies; it requires Git and a trusted isolated verifier. The actual scheduler/admission adapter, independent review, protected anchor acquisition, release packaging and project pilot are distinct gates. The version is staged, not published.

The reference [queue admission transaction](scripts/mads_research_admission.py) and [synthetic bare Git tests](scripts/test_mads_research_admission.py) bind READY, ORDER, role, lease, dependencies, current protected ref pins and the research gate to a unique atomic receipt. The receipt explicitly grants no source-write authority. A real project must install its trusted policy acquisition, canonical writer enforcement, admission/recovery and bypass tests before claiming operational integration.

The [reference source writer](scripts/mads_research_writer.py) revalidates admission and exact literal allowed paths, rejects unsafe Git modes and non-single-parent changes, verifies prepared ref locks and lease expiry, and atomically updates the scoped branch and unique consumed receipt. Its [tests](scripts/test_mads_research_writer.py) use a synthetic bare Git repository. This POSIX reference requires independently protected direct refs, authenticated policy/candidate caller, and exclusive canonical writer deployment; it does not prevent a raw Git writer outside that boundary and is not operational AURORA enforcement.

The [isolated receive boundary](scripts/mads_research_boundary.py) and [tests](scripts/test_mads_research_boundary.py) demonstrate deny-all canonical receive, verified object-only bundle intake and gated publication in temporary bare Git. A real UID separation test denies direct writes by the unprivileged user; the same-UID counterexample proves the hook alone is insufficient. No production installation, actor authentication or remote API enforcement is implied.


### v2.0.10 staged Parallel Flow candidate

Section 36 separates engineering from designated native execution roles, uses one contract-bound work graph and event stream, delegates bounded QA/integration, and preserves small integration trains, final acceptance and existing intake/STOP rules. [Reference planner](scripts/parallel_flow.py), [tests](scripts/test_parallel_flow.py), [design research](planning/research/MADS-36.md). This is a read-only scheduling reference, not deployed concurrent execution or write authority. The previous Research First candidate remains frozen; this stacked candidate is not a published release.

The staged §36.6 [delegated integration reference](scripts/integration_train.py) and [tests](scripts/test_integration_train.py) separate submission from protected acceptance for all engineering work, including architecture and Owner contributions. It assembles immutable candidate trees without ref writes; actual actor authentication, canonical protection and final acceptance remain external. [Research record](planning/research/MADS-36-INTEGRATION.md).

The [transactional staging adapter](scripts/integration_stage.py) creates a unique immutable staging ref after validating pinned policy, exact review records and guard refs in a prepared Git transaction. [Reference tests](scripts/test_integration_stage.py) cover actual Git races and ambiguous readback. It requires a protected authenticated launcher and never promotes main. Section 36.6.1 also standardizes historical blob-locator recovery and exact ordered patch reconstruction with additive provenance, not false acceptance.

### Consolidated v2.0.10 candidate

One cumulative candidate incorporates §32 successor broker, §33 trusted integrity, §34 historical intake, §35 Research First and §36 parallel/delegated engineering, including the alternate standing-authority proposal. [Local protected staging launcher](scripts/integration_launcher.py) uses Linux SO_PEERCRED and service-owned pins; [root-only tests](scripts/test_integration_launcher.py) exercise real distinct UIDs. It is a local intake-only reference, not a remote Git authority or final merge service. Previous draft versions are not releases. Full exact-head review, independent package verification and deployment-specific fencing remain mandatory.

### Neutral identities and elastic pool (§36.8)

Use one [universal engineer prompt](templates/mads/v2/UNIVERSAL-ENGINEER-PROMPT.ru.md). No fixed specialist roster or manual agent numbering. [Reference registry and dynamic planner](scripts/universal_pool.py), [tests](scripts/test_universal_pool.py), [research](planning/research/MADS-36-NEUTRAL-IDENTITY.md). Automatic ID registration is not authentication or source authority; legacy IDs and reviewer exclusion remain canonical. Protected principal mapping or explicitly cooperative enrollment is project-specific; the reference does not provision remote credentials or run agents.
