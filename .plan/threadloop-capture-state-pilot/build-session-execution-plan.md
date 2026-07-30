# Attempt 2 Execution Plan

Every step below is either a **runner wake** (one action, four explicit inputs, governed by
`.agents/skills/threadloop-runner/SKILL.md`) or an **operator action** (outside runner authority). The
split is not a convenience: the runner may only apply transitions whose input is literally `{}`, so any
transition carrying payload is operator work by construction.

The exact required work at each step comes from the live `session next` projection, not from this
document. Where this plan names a transition, it is the expected path, and a different projection wins.

## Setup (operator)

1. `threadloop init` in the pilot worktree. Creates `.threadloop/config.json` and a schema-7 database.
2. Commit pilot enablement: skill snapshot, pinned sensor caller workflow, ThreadLoop config, plan docs.
3. `threadloop session start` for the capture-state task. Retain the `session_id`.

## Lifecycle sequence

| # | Actor | Action | Input |
| --- | --- | --- | --- |
| 1 | runner wake | `queued -> framed` | `{}` |
| 2 | operator | `framed -> proof_ready`, binding the immutable proof plan | proof plan |
| 3 | runner wake | `proof_ready -> implementing` | `{}` |
| 4 | runner wake | `COMMIT_IMPLEMENTATION` — red tests, smallest change, one scoped commit | repository work |
| 5 | runner wake | `implementing -> verifying` | `{}` |
| 6 | runner wake | run the declared `make-verify` gate | gate |
| 7 | operator | pre-PR reviews at a pinned fixed point (both axes, read-only) | — |
| 8 | operator | `RECORD_PRE_PR_REVIEW_OUTCOME` | review outcome |
| 9 | runner wake | back to `implementing` if findings, then repeat 4-8 until the pre-PR review is clear | `{}` |
| 10 | operator | push the reviewed branch; invoke the pinned gate sensor; import signed CI | — |
| 11 | operator | `-> reviewing`; open the pull request; invoke the review sensor; import signed review | — |
| 12 | runner wake | `COMMIT_REPAIR` only if a genuine post-PR blocking finding exists, within budget | repository work |
| 13 | runner wake | `reviewing -> ready_for_human` | `{}` |
| 14 | operator | verify and export the audit; write the pilot report | — |

Steps 4 through 9 are the loop Attempt 1 could not perform. Each iteration produces its own scoped commit
and invalidates proof for the previous HEAD.

## Wake identity

One unique `wake_id` per delivery, matching `^[A-Za-z0-9][A-Za-z0-9._-]*$`. Reuse an id only to retry an
ambiguous duplicate delivery of that same wake, and only with the byte-identical retained request. The
transition idempotency key is always `runner:v1:<wake_id>:<expected_state_version>`.

Before any action starts, retain the record fields listed in
`.agents/skills/threadloop-runner/references/wake-record.md`, keyed by
`(repo_root, session_id, wake_id)`, with `action_started` written before invocation.

## Fresh-context requirement

At least one wake at step 6 or later runs in a genuinely cold process that receives only the repository
path, the runner skill, and the four wake inputs. No transcript, no prior-wake summary, no inferred
session id. If it cannot continue, that is a recorded usability failure and must not be patched by
supplying context.

## TDD order for step 4

Red first, in `tests/test_payments_api.py`:

1. authorized payment + new key -> one capture, one event;
2. same key retry -> identical response, no second event;
3. `captured` payment + new key -> conflict, no mutation, no event, no idempotency result;
4. `pending` payment + new key -> conflict, same assertions;
5. insufficient scope on capture -> `403` and no payment, event, or idempotency change;
6. wrong audience on capture -> `401` and the same no-mutation assertions.

Cases 5 and 6 are the coverage Attempt 1's review flagged as P2. Only after these fail for the right
reason does `src/signalpay_api/app.py` change.

`make verify` is not run inside the implementation wake. ThreadLoop runs it as the declared gate at
step 6, against a clean committed tree.

## Evidence retained outside the worktree

Under `~/Code/threadloop-pilot-artifacts/signalpay-capture-state-attempt2/`:

- `wake-handoffs.jsonl` — one append-only record per wake;
- `retained-wake-requests/` — the exact request retained before each action;
- `receipts/` — downloaded signed packages;
- `review-ledger.md` — every pre-PR and post-PR finding with provenance and disposition;
- `threadloop-audit.jsonl` — verified audit export;
- `pilot-report.md` — measurements, friction, and the Attempt 1 comparison.

Keep `.threadloop/state/`, receipt packages, wake records, and the pilot report out of the feature diff.
