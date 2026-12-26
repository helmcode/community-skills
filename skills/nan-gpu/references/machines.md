# GPU Machines

Use CLI 0.2.33+ for PyTorch and 0.2.38+ for headless Blender. On macOS or Linux, you can pack offline. For a running machine, go straight to **Reconnect**. For a local-only request skip sign-in and all network calls.

## Plan the work

- Split independent work into batches, such as simulation tiles, evaluation shards or training steps. Estimate input, intermediate state and output sizes first. If authorized, test checkpoint recovery with a small trusted example and compare it with an uninterrupted run. Packing alone never authorizes execution.
- Expect one on-demand RTX 3090 or 4090 selected from inventory, a four-CPU quota, 12 GiB RAM, no SSH and no network. The default runtime includes PyTorch with CUDA. Use the runtime's native dependencies. Bundle only reviewed Python modules and inputs. The program starts in `/tmp/project`. The writable 3 GiB `/tmp` is temporary and mounted `noexec`.
- Write one nonempty `/tmp/output.bin` (up to 512 MiB) and exit successfully. Package multiple results inside it if needed. No stdout or stderr logs are returned. Avoid collecting sensitive diagnostics.
- Save the **next** batch index plus all state required to continue, such as aggregates, weights, optimizer and random generator state. Close a temporary file and publish with `os.replace("/tmp/save.tmp", "/tmp/checkpoint.bin")`. At startup validate and restore `/tmp/resume.bin` if present. A checkpoint restores application data only. Use bounded, data-only formats. Never load executable pickles.
- Limit each checkpoint to 128 MiB. The service spaces saves and accepts up to 128 publications or 2 GiB total per rental. With `checkpoint_limited`, updates may be deferred or skipped. Trust only the latest confirmed `checkpoint.saved_at` and `checkpoint.sha256`. Host loss or cancellation can discard newer work.

For a worked example, see [the CLI's resumable grid calculation](https://github.com/helmcode/nan-cli/tree/v0.2.33/examples/gpu-machine). Do not fetch it for an offline request.

### Blender Cycles projects

1. Start with one representative frame from a trusted Blender 4.5 scene. Check the active camera and pack textures, fonts and other assets. Review embedded scripts and remove sensitive metadata and local paths. There is no interactive editor.
2. Put `main.py`, `scene.blend` and a reviewed `render.py` in the project root. In `main.py`, pass these arguments as a list to `subprocess.run` with `check=True` and no shell. Use this invocation inside the machine only.

   ```text
   /opt/blender/blender --background --factory-startup --disable-autoexec --offline-mode -t 4 --python-exit-code 1 /tmp/project/scene.blend --python /tmp/project/render.py
   ```

3. In `render.py`, set the Cycles preferences to CUDA, call `refresh_devices()`, enable only CUDA devices and fail if none are available. Set `scene.render.engine = "CYCLES"` and `scene.cycles.device = "GPU"`. Render explicitly with `bpy.ops.render.render(write_still=True)` to a known path in `/tmp`. Reject a cancelled render or missing image. See the [GPU Machines example](https://nan.builders/docs/dedicated-gpu-machines) for setup when online.
4. Include the frame, selected CUDA device, Blender version and timing in a bounded archive at `/tmp/output.bin`. After download, verify completion, GPU, frame IDs, dimensions and image quality before estimating a sequence. Budget for setup, transfers and collection. For long renders, split frames into batches that fit the file limits and checkpoint completed frames with their IDs. Repack and obtain separate upload and spending approvals when switching from a test project to a full sequence. Resume by skipping only verified frames.

## Check access for new hosted work

Follow **Establish access** in [the main skill](../SKILL.md) for CLI sign-in and credential safety. Before collecting hosted inputs, check this account privately.

```bash
nan gpu machines capabilities --json
```

Require exit zero, `version: 1`, `available: true`, the default `runtime: pytorch-v1` and compatible live limits. For Blender also require `blender-4.5-v1` in `runtimes`. If any requirement is missing, stop before upload, quote or launch. Never substitute PyTorch for Blender, switch accounts or change job types. This check guarantees neither inventory nor credit. Existing rentals still need monitoring and release verification.

## Prepare offline

Stage just the selected files in a fresh private directory. Include a nonempty root `main.py`. Exclude secrets, private data, hidden files, links and virtual environments. Use up to 4,096 regular files and 512 MiB including tar headers. Keep each relative path within 100 ASCII bytes. Use letters, digits and underscores, with dots and hyphens allowed after the first character of each component.

```bash
nan gpu machines pack ./project --out project.tar --json
```

Keep the plaintext archive private and outside the input directory. Require `local_only: true`. Review the contents of every entry in `files`, the total `bytes` and `sha256`. Report a safe summary. Stop here for offline work. An external host can read code, inputs, checkpoints and results. Get explicit permission to share this exact project before uploading, even for a price check.

## Upload and quote

Replace uppercase placeholders with verified values. Run each step separately. Never copy a token into a command or report.

```bash
# Only after approval to share the reviewed archive with the external host
nan gpu machines upload project.tar --sha256 REVIEWED_SHA256 --accept-external --json
```

On `upload_interrupted` or session expiry, keep the same account, bytes and digest. Use the project ID from the interruption hint. The CLI continues at the next 8 MiB part.

```bash
# Only after the same transfer was approved and interrupted
nan gpu machines upload project.tar --sha256 REVIEWED_SHA256 --accept-external --resume PROJECT_ID --json
```

Require `complete: true` and matching `bytes` and `sha256`. Use the returned `id` as PROJECT_ID. Neither upload nor quote rents a GPU. Choose one command for the requested runtime and adjust the example window to the user's needs.

```bash
# PyTorch
nan gpu machines quote PROJECT_ID --minutes 120 --json
```

```bash
# Blender
nan gpu machines quote PROJECT_ID --minutes 120 --runtime blender-4.5-v1 --json
```

- Require the reviewed digest and exact requested `runtime` in the quote. Save both with the quote ID for recovery. Show runtime, GPU, region, duration, `expires_at`, `hourly_micros` and total ceiling `max_micros` in EUR (1,000,000 micros per EUR). Use integer micros for spending decisions.
- The 15–480 minute service window includes staging and `collection_seconds` (currently 780). Eight hours leaves at most 467 minutes before staging deductions. Respect live limits. For `minutes_too_short` explain `min_minutes` and re-quote only within the user's instructions.
- The maximum also covers up to 45 minutes for startup and two for release. Costs can accrue from allocation even if the script never starts. For expired offers, changed pricing or missing capacity, report the issue. Never silently change terms.

## Start once

Get explicit approval for this quote, workload, duration and maximum. Record the quote ID and approved integer cap privately before launch. Use the exact quoted maximum within the user's authorized budget. Do not round up.

```bash
# Only after explicit spending approval for this quote
nan gpu machines start QUOTE_ID --max-micros APPROVED_MICROS --json
```

Record the returned machine `id`. On a lost response or `start_outcome_unknown`, first match `machines[].quote_id` using `list`. Follow the existing machine if found. Absence from the latest 50 records is inconclusive. Only replay the same authorized quote and cap. Never start a second rental to resolve uncertainty.

## Reconnect

Use the original account. Reauthenticate if necessary. After disconnecting, find the machine by quote ID or use its saved ID directly. [Dedicated GPU](https://cloud.nan.builders/gpu) also shows Machines history and costs.

```bash
nan gpu machines list --json
nan gpu machines get MACHINE_ID --json
nan gpu machines wait MACHINE_ID --timeout 9h --json
```

Closing a laptop, Ctrl+C, a read failure or `wait_timeout` ends local monitoring only. Billing may continue. Recheck with `get` or repeat `wait` on the same ID. Check server `deadline`, phase and checkpoint age. A terminal wait can also report failure. Verify release with `status` equal to `stopped` or `failed`. Report `failure_code`, final `cost_micros` and `billing_ended_at` if billed. Flag unconfirmed release explicitly.

```bash
# Only after the user requests immediate cancellation and understands possible progress loss
nan gpu machines stop MACHINE_ID --json
```

After a stop, including `stop_outcome_unknown`, check `get` before any retry and follow through to confirmed release.

## Retrieve files and recover

Require `phase: done` and an `output` manifest for success. For a checkpoint download require a confirmed `checkpoint`. Download only the requested available files before their individual `expires_at`. Completed uploads, outputs and checkpoints each last 24 hours from their respective publication.

```bash
nan gpu machines output MACHINE_ID --out result.bin --json
nan gpu machines checkpoint MACHINE_ID --out checkpoint.bin --json
```

Use new private destinations. The CLI checks size and SHA-256. Treat results as untrusted data. Do not execute them. Report the verified file, digest, expiry and settled charge. If the run failed, diagnose from the failure code and check saved progress before proposing another rental.

For a stopped or failed machine with an unexpired confirmed checkpoint, use the same project SHA-256 and runtime as the original quote. Both project and checkpoint need more than `max(180, minutes + 60)` minutes of validity left at quote and start. If necessary, obtain permission to re-upload the identical archive. Run the new-work checks above first. Choose only the matching command. If the service rejects the checkpoint, stop and report the incompatibility.

```bash
# PyTorch
nan gpu machines quote PROJECT_ID --minutes 120 --resume MACHINE_ID --json
```

```bash
# Blender
nan gpu machines quote PROJECT_ID --minutes 120 --runtime blender-4.5-v1 --resume MACHINE_ID --json
```

Verify the quoted runtime and project digest again. Check `checkpoint_sha256` against the intended confirmed checkpoint. Return to **Start once** for fresh approval. This is a new paid rental. There is no automatic replacement or process snapshot. Never use isolated Programs' `--recover` here.
