# Apollo on Vast • one paid worker at a time

This branch provides a build recipe, Blender worker, read-only account audit and tested control modules. It has no paid launcher, no keys and no scheduled service. Keep the current runner disabled for retries until the prebuilt image and an independently scheduled cleanup path have been verified. Do not deploy the older pilot-guard.js as the scheduler for this branch.

## Prove the image before spending

From the repository root on an ordinary Linux amd64 machine with Docker. Supply a reviewed Ubuntu 24.04 base digest and the absolute path to the extracted original pilot directory. Never add the kit to the build context.

```sh
set -eu
: "${BASE:?Set BASE to ubuntu:24.04@sha256 plus its approved digest}"
: "${PILOT_DIR:?Point to the private pilot directory}"
printf '%s\n' "$BASE" | grep -Eq '^ubuntu:24\.04@sha256:[0-9a-f]{64}$'
docker build --platform linux/amd64 --build-arg BASE="$BASE" -t apollo-worker:4.3.2 render_guard
docker run --rm --network none --mount "type=bind,src=$PILOT_DIR,dst=/input,readonly" \
  apollo-worker:4.3.2 /input/AP-V8-DIAG-FUEL-R5.blend --python-exit-code 1 \
  --python /opt/job/apollo_worker.py -- --mode preflight
```

Require BLENDER_RUNTIME_OK at build and APOLLO_PREFLIGHT from the second command. Verify 120 samples, CAM_Hero and CLEAN. Freeze the successfully tested image by registry digest. Entrypoint mode on Vast uses `runtype: "args"` and an argument array. SSH and Jupyter replace the entrypoint. This image expects local files. Connect Dot’s verified outbound transfer bootstrap before Blender via a dedicated wrapper or staging volume. Use the installed /opt/blender/blender. Remove runtime install and download steps. Never pass tokens in arguments. Retest the final wrapper and its image digest. A successful check of an archive alone cannot prove an image starts.

## Use the same five-second allocation

1. Before creating, run a round trip with disposable data through the real transfer path and verify destination bytes. Make signed capabilities object-specific and short-lived. Ensure controller and worker accept the same storage hosts. Limit retries, disk and bytes in the transfer layer. Never expose provider credentials inside the GPU container.
2. Use the approved 4090 and original file hash. Within that one allocation, substitute `--mode proof --frame 60 --output /work/frames --deadline-utc EPOCH_SECONDS` for the preflight argument. Confirm a real OptiX device, valid PNG and verified return. Abort immediately on failure. No waits on a GPU for a human review.
3. Only if remaining time and budget suffice, reuse the same output directory with `--mode clip --first 1 --last 120 --resume --output /work/frames --deadline-utc EPOCH_SECONDS`. Use a worker cutoff earlier than destruction. Keep a single Blender process for the range. Preserve .checks sidecars with every uploaded PNG. Missing or invalid proof blocks resume. Do not feed an old timing file into an empty output directory.
4. Stream checkpoints to private storage. Verify hashes and contiguous frames on the receiver. Destroy after verified return, on failure, or at the deadline even if uploads are incomplete. Do encoding on the CPU after release. Copy only the numbered PNGs into an empty delivery folder. Run `python3 tools/verify_apollo_pilot.py DELIVERY --output result.mp4` with Pillow, ffmpeg and ffprobe available. Review the decoded picture as well. This source has no external image maps. Test a packed-texture shot before scaling.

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
