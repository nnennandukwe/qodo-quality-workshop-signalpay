# ThreadLoop Consumer Pilot: Capture-State Safety (Attempt 2)

## Purpose

Answer one acceptance question with a real consumer-repository run:

> Can a coding agent use the ThreadLoop runner skill to implement a fresh SignalPay feature across
> separate wakes, preserve lifecycle and proof state, iterate locally before a pull request, respond to
> current review evidence, and stop at `ready_for_human`?

This is Attempt 2. Attempt 1 reached `verifying` and stopped at a genuine lifecycle deadlock: a confirmed
pre-PR review finding had no authorized path back to local repository work. That deadlock is the reason
ThreadLoop issue #69 exists. Attempt 2 runs against the lifecycle that closed it.

Attempt 1 evidence is retained unchanged and is not superseded by this run.

## Pinned fixed points

| Item | Value |
| --- | --- |
| ThreadLoop source | `6a59de94a354a4b0584e34cf98bfe5f4fc38a15f` (merged `main`) |
| ThreadLoop package SHA-256 | `8c0b61092ab8cd29fb79d901fb1e55e44970f934d651287c0fcfb686d55f8222` |
| Runner skill SHA-256 | `77d73d15555e9e2bf4df77f3275d5e7bb137103493d7fadb6469e6560d7de34b` |
| SignalPay baseline | `a6e832cd8a5e031a3ea65729e04f1406ccf59b88` |
| Pilot branch | `feat/threadloop-capture-state-pilot-2` |

Contract versions this pilot binds: protocol `4`, `sessionNext` `4`, `proofPlan` `3`, `handoff` `3`,
storage schema `7`.

The runner skill is now merged, so this pilot uses a reviewed commit on `main` rather than the pre-merge
snapshot Attempt 1 had to pin. Both reusable sensor workflows are pinned to the same ThreadLoop SHA.

## Feature: capture-state safety and retry semantics

Governing rules: `PAY-010` (new transitions explicit and tested), `PAY-002` (auth and scope checked
before mutation, proven by no-mutation assertions), `PAY-004` (retry returns the original response and
emits no duplicate event), `PAY-001`, `PAY-003`, `PAY-005`, `PAY-006`, `PAY-007`.

Required behavior:

1. Only an `authorized` payment may begin a new capture.
2. An exact idempotent retry of a successful capture returns the original response and emits no second
   event.
3. A new idempotency key against a `captured` payment fails without mutating payment state, events, or
   idempotency results.
4. A new idempotency key against a `pending` payment fails the same way.
5. Existing auth, scope, camelCase response, and event contracts stay stable.

### Failure-path coverage carried forward from Attempt 1

Attempt 1's pre-PR review confirmed one P2 on two independent axes: capture auth rejection was not proven
to be side-effect free. `PAY-002` requires that assertion and `PAY-007` requires failure-path coverage.
Attempt 2 includes it in the planned behavior rather than discovering it at the review gate:

- the insufficient-scope `403` capture path asserts unchanged payment, events, and idempotency results;
- a wrong-audience `POST /payments/{id}/capture` case asserts the same.

## Authority boundary

ThreadLoop owns lifecycle truth, proof plans, receipts, review evidence, repair budget, guarded
transitions, and audit persistence.

The runner skill owns the procedure for one wake and performs at most one action per wake. It may never
push, open or merge a pull request, approve, deploy, publish, rotate secrets, activate policy, recover a
blocked session, or run `threadloop init`.

The operator owns wake delivery, the retained wake record, schema migration, proof-plan binding, pre-PR
review outcome recording, push, sensor invocation, evidence import, and pull-request creation.

The human owns approval, merge, and policy authority. The pilot stops at `ready_for_human`.

## Pre-PR iteration (new in Attempt 2)

The lifecycle now permits:

```text
verifying        -> implementing | pre_pr_reviewing | reviewing | repairing
pre_pr_reviewing -> implementing | reviewing
```

Consequences for this pilot:

- `COMMIT_IMPLEMENTATION` may recur across any number of serialized pre-PR `implementing` wakes, so the
  feature is no longer required to land in exactly one commit.
- A pre-PR finding is recorded through `RECORD_PRE_PR_REVIEW_OUTCOME`, which carries non-empty input and
  is therefore an operator action, not a runner-synthesized transition.
- `PRE_PR_REVIEW_BOUNDARY_REQUIRED` forces the session through `pre_pr_reviewing` before `reviewing`, so
  the pre-PR gate cannot be skipped by going straight to a pull request.
- Pre-PR iteration must not consume repair budget. The budget limit is `3` and must still read `3`
  remaining when the pilot reaches `reviewing`.
- Any new commit invalidates prior local and signed proof for the old HEAD; fresh proof is required.

## Definition of done

- The merged runner skill governs every wake; no replay test, fixture, or extracted controller is a
  SignalPay dependency.
- Every wake has a retained record and starts at most one action.
- The capture-state feature is implemented from red tests, across as many pre-PR `implementing` wakes as
  the work needs.
- Existing capture, auth, idempotency, response, and event contracts still pass.
- At least one later wake runs in a genuinely fresh agent context with no transcript inheritance.
- Both independent pre-PR reviews are clean at a pinned fixed point before any push.
- The session passes through `pre_pr_reviewing` before `reviewing`.
- Repair budget reads 3 of 3 remaining on entry to `reviewing`, proving pre-PR iteration consumed none.
- Current local, signed CI, and signed review evidence is imported for the actual feature HEAD.
- Any genuine post-PR blocking finding is repaired within budget and reverified.
- The session reaches and stops at `ready_for_human`.
- Audit verification and export reconstruct the lifecycle and authority handoffs.
- The pilot report records technical evidence, manual coordination cost, and a comparison with Attempt 1.
- No scheduler, controller, queue, lease, provider abstraction, dashboard, or hosted service is added.

## Out of scope

Extracting anything from `runner-replay.test.ts`; changing ThreadLoop lifecycle, schema, protocol, CLI, or
runtime; touching SignalPay PRs #1, #2, #4, or #7; runner-owned push, PR, approval, merge, deploy,
publish, secret rotation, or policy activation; manufacturing a review defect to force a repair cycle;
same-checkout multi-agent execution; modifying Attempt 1's worktree, branch, or session.

## Recovery rules

- Missing or invalid wake input: run no ThreadLoop command; the operator corrects the invocation.
- Dirty worktree: preserve exactly and stop. Never clean, reset, stash, or discard.
- Root, branch, HEAD, session, or protocol mismatch: stop and record observed facts.
- `SESSION_SCHEMA_MIGRATION_REQUIRED -> MIGRATE_SESSION_SCHEMA`: operator runs `threadloop init`, then
  rereads `session next`. The runner must not migrate.
- Ambiguous transition: retry only the byte-identical retained request after revalidating the Git
  snapshot. Never mint a new idempotency key in the same wake.
- `STATE_VERSION_CONFLICT`, `IDEMPOTENCY_CONFLICT`, `TRANSITION_GUARD_FAILED`, `STATE_CORRUPTED`: stop.
- Repository or gate action: never replayed.
- Crash during repository work: preserve the worktree, mark the outcome unknown, hand to a human.
- Missing, stale, or corrupt proof: stay in the current state and follow the exact required-work handoff.
- Blocking review finding: enter repair only through the executable reviewing-to-repairing transition and
  within budget.
- Clean review: do not invent a defect to exercise repair.
- Fresh-context wake cannot continue: record a failed usability criterion; do not supply hidden context.
- Unknown required-work code: fail closed and hand to the operator.
- `ready_for_human`, `blocked`, `completed`, or exhausted budget: stop for human authority.
