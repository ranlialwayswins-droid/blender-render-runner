# Apollo 13 R5 fuel-cell pilot — offline preparation

- One source: the nested OptiX pilot kit; source hash and native timing are included in it.
- One requested output: 1920x1080, 24/1 fps, 120 numbered frames, exactly 5.000 seconds. No CPU rendering fallback.
- Verify and encode: `python3 verify_encode.py FRAME_DIRECTORY --output Apollo13-Fuel-Cell-R5.mp4`. This rejects missing or extra files, wrong raster, corrupt PNGs, and output overwrite. A full-size synthetic encode verifies delivery format, not Apollo image quality or performance.
- No code in this offline kit rents a GPU, sends a project file, adds credentials, or alters billing. The public vendor instance creation schema does not provide a documented renter wall-time or all-in spending cap. A process timeout alone does not stop a rental. Stopped storage can still cost money.
- Before a paid test, independently prove the run watchdog starts before rental, can identify only this authorized instance (no destructive action based on labels alone), and can destroy and confirm its absence on failure. Validate private asset ingress and output recovery before GPU startup. Pin the host, image, GPU, quote and all launch parameters; do not auto-retry ambiguous creates. No start unless paid authority and billing settings are verified.
- Keep model and credentials out of the GitHub repo. The private Library contains the local pilot kit; GitHub only contains the read-only Vast connection check.

## Colour review and startup failures

- The pilot uses colour-managed Blender PNGs from the native scene. Keep its saved view transform, look and exposure; do not apply another display transform during the MP4 encode. If a later delivery uses scene-linear EXR, apply the approved display transform once before the review encode. Inspect a frame decoded from the final MP4 alongside the authored PNG for colour and shadow fidelity; format validation by itself is not a visual sign-off. [Blender colour management](https://docs.blender.org/manual/en/4.3/render/color_management.html).
- Set short finite startup and no-frame bounds before any rental. Treat `exited`, `unknown` and `offline` as failures requiring cleanup and fresh inventory verification, not reasons to wait indefinitely or rent again. A host’s offer expiry is not a cleanup receipt. [Vast SDK failure handling](https://docs.vast.ai/sdk/python/quickstart).
