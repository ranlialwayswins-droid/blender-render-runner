# Apollo R5: public software image release status

**Ready:** the software-only Blender 4.3.2 image is public. A fresh worker pulled the pinned digest and verified the full Python-to-Blender argv entry point and a synthetic video encode/decode. The private Apollo scene and scripts were checked separately; the scene preflight confirms 120 frames at 24 fps, 1920×1080, 1024 Cycles samples, CLEAN layer and CAM_Hero.

**Not a release:** no new GPU has been rented. The old production launcher points at a different runtime. Do not point it at a new image without first using the dedicated argv and private-transfer contract. No apt/install at paid boot, no CPU fallback, no second create after ambiguity.

## Operator checks before the approved GPU attempt

1. Use the pinned public software digest in `public-launch.mjs` and a single, immutable bootstrap from `public_worker.py`. Lock the bootstrap SHA and include it in the approved handoff record. Do not put scene/worker source in the public image.
2. Attach time-limited access to the prepared private input, one private PNG upload target, one private MP4 upload target, a proof hash endpoint and a metadata-only status endpoint. Independently read and hash the real PNG before issuing the proof response. Do not record any scene, frame, video or scoped URL in Vercel storage or in GitHub.
3. Wire the live rent and release path to the independently executing watchdog, a durable one-shot claim and the actual verified offer. Calculate the approved per-run planned ceiling using compute, storage, transfer and cleanup reserve. Abort before create if the watchdog heartbeat cannot be observed or the quote exceeds the ceiling. Exact Vast contract ID must come from the original successful create response, not a label search. An ambiguous response is never grounds for another create.
4. Start only one RTX 4090 OptiX attempt. Frame 60 is the first real render and is reused. Continue automatically only if the observed frame rate fits the remaining window. On any failure or output upload, shut down the bound rental and verify absence from the account inventory.
5. Verify the returned file independently: 1920×1080, 120 decoded frames at 24 fps, exactly 5 seconds. Report boot/transfer/render times separately and confirm teardown.

Offline results: [exact launch and encode](https://github.com/ranlialwayswins-droid/blender-render-runner/actions/runs/50721492643); [anonymous pull](https://github.com/ranlialwayswins-droid/blender-render-runner/actions/runs/50720028316/attempts/4). These are not GPU results.
