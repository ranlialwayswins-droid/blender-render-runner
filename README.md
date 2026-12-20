# Vast.ai connection check

This scaffold only checks credentials. It cannot rent or destroy instances, upload
media, render, change billing, or automatically start jobs. Private Blender assets
stay out of the repository. The existing offline Blender queue is separate.

1. In the [Vast API Keys console](https://cloud.vast.ai/manage-keys/), create a
   scoped key for listing your instances. Vast defaults new keys to full account
   access: do not use that default. Do not grant create, delete, or billing access. See the [Vast API key guide](https://docs.vast.ai/guides/reference/api-keys).
2. In the **private render-automation GitHub repository**, open **Settings →
   Secrets and variables → Actions → New repository secret**. Name it
   `VAST_API_KEY` and paste only the key into **Secret**. Do not paste it in chat,
   commit it, enter it on the Vercel site, or add it as an ordinary GitHub variable.
3. With the workflow committed on the reviewed default branch, choose **Actions →
   Vast.ai connection check → Run workflow** (choose the default branch). The job
   prints just a sanitized result, not IDs, labels, credentials, or response bodies.
   An empty instance list is a valid success. If this repository contains unrelated
   workflows or broad write access, use a dedicated private repo or a protected
   environment instead of giving those workflows a repository secret.

The check calls [Vast's documented instance-list endpoint](https://docs.vast.ai/api-reference/instances/show-instances)
once, requesting one ID, rejecting redirects, and using a bounded response and
request timeout. Local tests: `python3 -B -m unittest -v`. The true GitHub/Vast
handshake, permissions and availability are **not yet tested live**.

## Paid pilot — deliberately not implemented or enabled

Proceed only after the read-only connection succeeds and there is a separate
approval for a **single synthetic** render with a specific offer ID, pinned image
digest, host and GPU, storage size/transfer ceiling, quoted component rates,
maximum elapsed lifetime, and total USD ceiling. Re-check these before rent;
changing offers or rates invalidates the approval. An hourly price, local timeout,
or GitHub cancellation is not a provider-enforced cost cap: startup, storage,
egress, and cleanup delays matter. If these cannot be bounded, do not auto-launch.

Before connecting the paid workflow:

- Use a dedicated restricted Vast workspace/account or subaccount, a separate
  launch credential, and a cleanup credential restricted to that isolated
  account. Review account auto-recharge. Do not use the read-only key for mutations.
- Use a separate protected GitHub environment with manual review and a single
  concurrency slot, but first confirm the plan actually supports Required
  Reviewers for a **private** repository. On Free, Pro, and Team, GitHub documents
  this control as public-repo-only. Keep this repo private; if a paid execution
  gate cannot be enforced independently, do not add a paid credential or deploy
  a paid workflow. Approve the exact quote recorded in a short-lived manifest
  before launch. No fallback offer, auto-retry of creates, external triggers,
  or protected-branch bypass.
- Before create, durably reserve a deterministic, unique ownership label for that
  approval, registered in an external ledger with expiry and consumed state. Set
  it on create and forbid renaming in automation. Vast labels themselves are
  editable, not immutable; never treat a matching label alone as proof. Reconcile
  a lost/ambiguous create response by querying for that exact label within the
  isolated account and recording the returned contract ID; quarantine ambiguity
  rather than retrying rent.
- Cleanup must run in normal/error exit and via an independently hosted watchdog
  with durable records, its own credentials, heartbeat, fixed expiry, and alerts.
  A GitHub follow-on job or cron alone is not an independent fail-safe. Match the
  exact contract ID plus label against the pre-recorded ownership and provider
  inventory before destroying anything. Verify removal through an authoritative
  query after destroy and inspect the bill separately; stopped is not removed.
  Got a timeout? Reconcile; never claim there are no residual charges or rentals
  unless verified. Keep a manual Vast console recovery link ready.
- Prove no orphan in mock cancellation, lost create response, duplicate trigger,
  changed quote and delete failure scenarios. Then run one separately approved
  real GPU pilot with a generated cube only, no private inputs. Confirm OptiX,
  checkpointed output and end-of-run provider inventory before considering any
  production handoff.

Vercel is not required. If added later, it can display non-sensitive run status
only; never pass the Vast key or private bundle links through browser code.
