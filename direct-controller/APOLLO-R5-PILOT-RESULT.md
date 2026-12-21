# Apollo R5 paid pilot — terminal result
**Failed; rental verified removed. Do not retry without a fresh run approval.**

- Approved cap: US$1 planned spend, one Apollo attempt.
- Actual Vast instance: `67065789`, accepted 2026-12-21 03:55:16 UTC. The preceding offer check created no machine.
- It was still loading at 04:03:16 UTC. Exact provider read at 04:08:46 UTC confirmed running and matched the authorized receipt, generated label, machine, and start date.
- Exact instance logs showed two `APOLLO_STOP proof-and-render` records at the 04:10:41 UTC check. No successful movie upload receipt was observed. The worker redacted the underlying exception, so this is not evidence of a specific Blender, OptiX, transfer, or frame-time fault.
- DELETE returned HTTP 200 and the authenticated full account inventory confirmed the instance absent at 04:13:10 UTC. The independent monitor independently confirmed absence. Total elapsed rental window was about 18 minutes; this does not establish billed cost or rendering time.
- Paid launch toggled off and scoped object configuration cleared. The Apollo original and private render kit remain unchanged.

## Changes to carry forward
1. Vast offer responses can use `verification:"verified"`; the older filter looked for a boolean and incorrectly excluded qualifying offers. Do not infer price from an empty locally filtered list.
2. Use the canonical **trailing-slash** exact-instance route to bind and stop Vast instances; the no-slash route with redirects disabled failed. Keep exact original receipt, label, machine and start checks, and confirm deletion via inventory rather than treating HTTP 200 as verified release.
3. Treat container boot time as billable. Verify provider/image readiness earlier, cache reusable runtime software where available, and enforce a startup/no-frame timeout that is genuinely exercised alongside the render. Do not infer render progress from the provider's `running` state.
4. For any future approved attempt, preserve safe, stage-specific failure evidence rather than hiding every worker exception under one status. Keep raw credentials and scoped media URLs out of all logs. First prove one real frame and the performance budget before approving longer sequences.

[Original accepted rental log](https://vercel.com/plantpilot-2025s-projects/vast-render-shutdown/GymLzCa6WP3fSSyUprFBdCQwWdTC) · [Worker failure evidence](https://github.com/ranlialwayswins-droid/blender-render-runner/actions/runs/50726162214) · [Verified teardown log](https://vercel.com/plantpilot-2025s-projects/vast-render-shutdown/AkHZU8M3Af3nY5AFY5tEDvcxPC)
