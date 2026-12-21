# Space at the Limit · offline shot preparation

This branch prepares individual clean plates for Apollo 13, ISS and Curiosity. It has no network client or GPU provisioning code. Assets and outputs stay outside the checkout. The existing Apollo pilot remains the first connection test.

| Episode | Shots | Usable seconds | Output at 24 fps |
| --- | ---: | ---: | ---: |
| Apollo 13 | 11 | 76 | 1,824 |
| ISS | 8 | 70 | 1,680 |
| Curiosity | 12 | 83 | 1,992 |

The counts describe the available cuts. They do not establish edit approval or a request to run the batch. There are 26 native scenes. The six landing cuts share one source and use its separate camera markers, including the clearance cut on source frame 353.

## Build on the staging machine

Use Python 3.10 or later and Blender 4.3.2. Work from this directory. Point BLENDER at the executable if necessary. Keep the private input and output folders outside the repository. The new output directory must be separate from the input tree.

The 11 directly stored R5 files are pinned by checksum. The other 15 files are reproducible revisions. Supply their registered originals, either as individual files or inside their original ZIPs. The program checks each input before rebuilding. It checks the new Blender file and records its actual checksum because saving a second time can change the binary. It never accepts an unregistered replacement based on a filename.

```bash
python3 prepare.py --list
python3 prepare.py --inputs /private/sources --out /private/test --shot AP-V8-DIAG-FUEL
python3 prepare.py --inputs /private/sources --out /private/plates
```

Each successful job ZIP contains a packed native Blender scene, job.json, worker.py and SHA256SUMS.txt. The packer opens the isolated source twice and checks layer, lighting, packed image decoding, colour, camera cut positions and frame ranges. An incomplete run lacks complete.json. A ZIP is usable only after its receipt and hashes pass. Do not commit generated files.

## Validate on a clean worker

Extract one job into a new directory. Verify the ZIP against the staging receipt before extraction. Run the following from the extracted folder, substituting the actual filename of the single scene.

```bash
sha256sum --check SHA256SUMS.txt
blender -b --factory-startup --disable-autoexec AP-V8-DIAG-FUEL-R5.blend --python-exit-code 1 --python worker.py -- --mode preflight
```

Preflight requires no GPU. Preserve the saved colour transform exactly once. Check the native three-dimensional geometry, exposure and texture response on a Cycles frame before signing off. The browser preview has separate material and shadow approximations.

On an approved worker with a separate external shutdown mechanism, proof mode accepts a one-based output frame and a fresh output path. For example, a proof of CUR-V8-CONTACT with `--mode proof --frame 101 --output /private/contact-proof` samples native frame 245. This checks the landing file's 13 packed images. The fuel-cell pilot has zero image textures. Clip mode uses `--mode clip --output /private/clip` for one named job. Both sampling modes require exactly one visible OptiX device. Use separate directories for proofs and clips.

## Review gates

- Only the approved Apollo test follows the existing pilot contract. Its 120 frames sample source time 16 through 164.75 in 1.25-frame steps. Verify the numbered PNGs, 1920 × 1080 dimensions, 24 fps, 5.000 seconds and the final decoded picture against the original PNG. The existing validator is tools/verify_apollo_pilot.py.
- Preserve the original scene timing. The 25 shots authored at 30 fps lose their 15-frame handles at both ends and are sampled at fractional native frames. The other six use their native 24 fps intervals. The preview-range switch is disabled so both extra landing camera cuts remain accessible.
- Use the worker even for a local proof. It fills only the identified empty ISS slots in memory. It validates the face counts, uses provisional metal finishes and hides the audited two-triangle helper where applicable. The source stays intact. Approve highlights and surface consistency separately. Cargo is a captured pose. EVA is a camera move. Separate R6 motion studies have no automatic substitution.
- Verify private transfer, independent teardown on failure, output recovery, job limits and absence of the instance after destruction before treating paid operation as unattended. No workflow in this folder rents a machine or cleans up a lease.

## Verification boundary

The 31 timing entries, original registration hashes and native source checks were reviewed separately. The 15-scene revision script has earlier Blender reopen evidence. The integrated packer and worker remain pending an end-to-end Blender run. Two large Apollo orbital files have earlier verified reopen records. Repeat their isolated checks on a machine with sufficient memory. A failed check must keep that job out of the queue.
