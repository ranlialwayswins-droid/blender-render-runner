# Apollo 13 • one five-second pilot on Vast

## Use the retained image

Use this exact Linux amd64 image. Never copy its Blender binary into a stock instance. Job inputs and access keys stay outside the image and repository.

```text
ghcr.io/ranlialwayswins-droid/blender-render-runner/apollo-runtime-r5-d956615b@sha256:112bc02579dfd1943f2c9eeb99922dcea8fe960db18513ea4bdc0b3fb5b097df
```

[Build and independent pull results](https://github.com/ranlialwayswins-droid/blender-render-runner/actions/runs/50714783466) · [Private image](https://github.com/users/ranlialwayswins-droid/packages/container/package/blender-render-runner%2Fapollo-runtime-r5-d956615b) · [Read-only account snapshot](https://github.com/ranlialwayswins-droid/blender-render-runner/actions/runs/50701425594/job/156493120416)

The build and the fresh pull on a second GitHub host both passed on 20 December 2026. Vast access is a separate check. The build uses Dockerfile.vast and Blender 4.3.2. The network-disabled Cycles test uses a synthetic factory scene on CPU. The real Apollo preflight runs separately. A GPU frame still requires the protected operator. The older Ubuntu Dockerfile is for separate development only.

## Handoff to the existing authenticated controller

1. Use a restricted registry reader with access to this private package only. Supply registry login through the provider's protected image_login field. Never send the GitHub build token to Vast. Keep credentials out of shell arguments, job definitions, logs and source. Check the [Vast API](https://docs.vast.ai/api-reference/instances/create-instance) and [GitHub package permissions](https://docs.github.com/en/packages/learn-github-packages/about-permissions-for-github-packages).
2. On the controller's Docker host with that registry identity, run the following non-billable checks from the repository root. The second command pulls the exact digest and mounts the real R5 blend read-only. Require a passing result with that source before renting. Missing read access means hold.

```sh
node render_guard/release.mjs
node render_guard/release.mjs "$PILOT_DIR/AP-V8-DIAG-FUEL-R5.blend"
```

3. Use the same single attempt across all operators. Refresh inventory and reserve a single job in a shared durable ledger. Do not reuse an earlier lease or create a second attempt if another operator has already claimed this job. Confirm a new object-scoped return path including a PNG receipt for frame 60. Require real transfer checks, a qualified offer and a working independent destroy timer. Supply the controller's protected callbacks to quoteForPilot and submitPilot in release.mjs. It has no provider credential or standalone purchase endpoint. Never set evidence flags just to pass admission.
4. Use the retained image with Vast Entrypoint mode (`runtype=args`). The image uses /usr/bin/env and takes an argv array. Stage the checked kit plus pilot.py through the existing private transfer path. The wrapper should import pilot and call `pilot.run(source, output, release_epoch, return_proof)`. Use a fresh output directory, a fixed absolute lease expiry in Unix seconds and a bounded proof receiver that returns the remote SHA-256. Blender and the checked worker are already installed at /opt/blender/blender and /opt/job/apollo_worker.py. Avoid any runtime installation, SSH setup or fallback image.
5. The pilot checks the real scene, renders frame 60 on one OptiX RTX 4090 and waits for acknowledgement. It reuses that frame for the 120-frame clip if the time estimate fits. The wrapper must return verified outputs and call the independent cleanup service on every terminal result, including exceptions. Verify destruction and posted costs separately. Never pay to wait for a manual review.

## Budget for each run

The controller must read a fresh approval for each run. The image and the runner carry no default dollar amount. The US$1 approval from 20 December 2026 applies only to the one pending Apollo R5 attempt. No later run inherits it. Keep actual approvals outside the repository.

| Required field | Meaning |
| --- | --- |
| `jobKey` | Unique run ID, shared by all operators and unchanged if the same request is retried |
| `approvalRef`, `submitRef`, `accountRef` | Trusted approval, submission and provider account references |
| `maxJobCents` | Positive integer in US cents covering the whole run |
| `maxUsdPerHour` | Highest approved hourly price including selected storage |
| `maxUsdPerGb` | Highest approved rate in either transfer direction |

Use `quoteForPilot(quote, approval)` before arming. Show the estimated reserve and the approved maximum side by side. The estimate uses up to 30 minutes including startup, two additional minutes for cleanup, 8 GB down, 2 GB up and a 25% margin. At US$0.50/h and US$0.05/GB it reserves 96 cents. A 95-cent run is rejected. A larger budget does not change the quote, extend the timeout or authorize another purchase.

A missing or invalid budget, a price above a rate ceiling or insufficient funds blocks the request before purchase. The handoff hash binds the amount, rates and run identity. A changed approval needs a new proof. Keep the campaign cap and shared job ledger in force across runs. The previous timer or receipt cannot authorize a second rental. Transfer limits and independent cleanup must be enforced by the protected controller. Billing delays can exceed the estimate.

The retained image uses `/usr/bin/env` as its entrypoint. The separate launch contract on main currently expects bare `--preflight` and `--render` arguments. Do not send those alone to this image. Verify the same complete command and transfer wrapper on an isolated machine before a paid launch.

## Run the checks

Node 24 and Python 3.11+ on Linux. The following commands work offline.

```sh
node --test shutdown-draft/*.test.mjs render_guard/*.test.mjs
python3 -B -m unittest discover -s render_guard
python3 -B -m unittest discover -s tools
node render_guard/budget.mjs render_guard/example.json
```

The synthetic example reserves 26 US cents. It has invented prices and speed, and grants no authority. Replace every input with approved values. Budget the container pull, data, outputs and retries. Timing includes boot and final transfer. Cleanup headroom and margin are additional. Use decimal GB and the total hourly quote at the selected disk allocation. Never add a disk charge twice. Exclude external volumes from the pilot. Reject stale quotes, missing costs, changes and jobs that will not fit.

## Wire the controller

- Initialize `new Book(absolutePath, {accountRef, capCents, slots:1}, true)` once on persistent local storage on a single trusted controller. Reopen without the third argument. Pass it as budget to submitOnce. Never give clients control over policy, approval, trusted clock, quote, lease or event callbacks. Bind an immutable job key to the scene, driver, settings and frame range. Enforce a single approved configuration digest and no overlapping ranges in the queue. The book stores approval and quote objects, so pass only the fields in the example and checkedAt, without secrets. Limit SQLite access to the operator. For multiple schedulers use a shared transactional service with unique claims and serialized balance checks. Never place separate SQLite files on ephemeral functions.
- A quote adapter must supply a fresh checkedAt in epoch milliseconds. Verify provider, account, host, offer, exact GPU count and model, reliability, disk, workload, image and all rate fields. Map dph_total to usdPerHour, inet_down_cost and inet_up_cost to usdDownloadPerGb and usdUploadPerGb. Require an independent durable timer to attest to the bound approval before purchase. The createExact adapter must use the approved entrypoint and digest, perform a single request with automatic retries disabled and capture the original new_contract as newContract. See control.test.mjs for injected callbacks. Treat any outcome except bound as a hold for inspection. Never resubmit to solve a lost reply.
- Schedule watch.mjs tick outside the GPU and submitter on terminal events, at absolute expiry and every 10 seconds through the authorized retry window. Read from the authoritative store on each call. Pin progressDue to the earlier of the deadline and a measured startup or frame timeout. Advance only on new verified output. Use an immutable timestamp for each terminal event. Bound each read. Use a separate supervisor to kill a hung local Blender process. A timer in a request handler cannot guarantee cleanup.
- On hold-and-alert keep the reserve, pause intake and alert immediately. For recover-receipt, validate the saved original response against the exact provider record, then bind with the existing lifecycle reducer. A lost original reply needs manual reconciliation in the dedicated account. A matching label alone never permits deletion. Retry reads and authorized cleanup with a fresh binding until the grant expires. Escalate unresolved items to the owner immediately. Never silently extend authority.
- Persist verified-absent evidence before calling Book.absent. Confirm a second independent read. Only call Book.settle after final itemized charges are available, rounded up in cents. Posted amounts can lag. A discrepancy freezes new jobs. Separate daily and project allowances in a central scheduler before adding concurrent workers. The local book implements one non-renewing campaign cap. No client-side estimate or timer guarantees a maximum bill.

## Check the account

Use a dedicated VAST_AUDIT_KEY from a secret store with list permission and, for a contract check, charges read permission. Never paste keys into a command or chat. The dates are inclusive UTC. Use the actual ID from the original receipt.

```sh
python3 -B render_guard/vast_audit.py --inventory-only
python3 -B render_guard/vast_audit.py --instance-id "$CONTRACT_ID" --start 2026-12-20 --end 2026-12-21
```

Exit 3 indicates an incomplete read. Zero instances is a snapshot. A missing or incomplete bill remains unresolved.

[Launch mode](https://docs.vast.ai/guides/instances/docker-environment) · [Offer fields](https://docs.vast.ai/api-reference/search/search-offers) · [Create](https://docs.vast.ai/api-reference/instances/create-instance) · [Retry settings](https://docs.vast.ai/sdk/python/rate-limits) · [Inventory](https://docs.vast.ai/api-reference/instances/show-instances) · [Destroy](https://docs.vast.ai/api-reference/instances/destroy-instance) · [Charges](https://docs.vast.ai/api-reference/billing/show-charges) · [Billing](https://docs.vast.ai/guides/reference/billing)
