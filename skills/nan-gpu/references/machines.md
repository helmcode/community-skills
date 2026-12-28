# GPU Machines

Use CLI 0.2.33+ for PyTorch, 0.2.38+ for headless Blender and 0.2.46+ for Unreal. On macOS or Linux, you can pack offline. For a running machine, go straight to **Reconnect**. For a local-only request skip sign-in and all network calls.

## Plan the work

- Split independent work into batches, such as simulation tiles, evaluation shards or training steps. Estimate input, intermediate state and output sizes first. If authorized, test checkpoint recovery with a small trusted example and compare it with an uninterrupted run. Packing alone never authorizes execution.
- Expect one on-demand RTX 3090 or 4090 selected from inventory, a four-CPU quota, 12 GiB RAM, no SSH and no network. The default runtime includes PyTorch with CUDA. Use the runtime's native dependencies. For Python, bundle only reviewed modules and inputs. The program starts in `/tmp/project`. By default the writable 3 GiB `/tmp` is temporary and mounted `noexec`.
- Write one nonempty `/tmp/output.bin` (up to 512 MiB by default) and exit successfully. Package multiple results inside it if needed. No stdout or stderr logs are returned. Avoid collecting sensitive diagnostics.
- Save the **next** batch index plus all state required to continue, such as aggregates, weights, optimizer and random generator state. Close a temporary file and publish with `os.replace("/tmp/save.tmp", "/tmp/checkpoint.bin")`. At startup validate and restore `/tmp/resume.bin` if present. A checkpoint restores application data only. Use bounded, data-only formats. Never load executable pickles.
- On default storage limit each checkpoint to 128 MiB. The service spaces saves and accepts up to 128 publications or 2 GiB total per rental by default. Medium and large allow 4 GiB and 16 GiB total respectively. With `checkpoint_limited`, updates may be deferred or skipped. Trust only the latest confirmed `checkpoint.saved_at` and `checkpoint.sha256`. Host loss or cancellation can discard newer work.

For a worked example, see [the CLI's resumable grid calculation](https://github.com/helmcode/nan-cli/tree/v0.2.33/examples/gpu-machine). Do not fetch it for an offline request.

### Blender Cycles projects

1. Start with one representative frame from a trusted Blender 4.5 scene. Check the active camera and pack textures, fonts and other assets. Review embedded scripts and remove sensitive metadata and local paths. There is no interactive editor.
2. Put `main.py`, `scene.blend` and a reviewed `render.py` in the project root. In `main.py`, pass these arguments as a list to `subprocess.run` with `check=True` and no shell. Use this invocation inside the machine only.

   ```text
   /opt/blender/blender --background --factory-startup --disable-autoexec --offline-mode -t 4 --python-exit-code 1 /tmp/project/scene.blend --python /tmp/project/render.py
   ```

3. In `render.py`, set the Cycles preferences to CUDA, call `refresh_devices()`, enable only CUDA devices and fail if none are available. Set `scene.render.engine = "CYCLES"` and `scene.cycles.device = "GPU"`. Render explicitly with `bpy.ops.render.render(write_still=True)` to a known path in `/tmp`. Reject a cancelled render or missing image. See the [GPU Machines example](https://nan.builders/docs/dedicated-gpu-machines) for setup when online.
4. Include the frame, selected CUDA device, Blender version and timing in a bounded archive at `/tmp/output.bin`. After download, verify completion, GPU, frame IDs, dimensions and image quality before estimating a sequence. Budget for setup, transfers and collection. For long renders, split frames into batches that fit the file limits and checkpoint completed frames with their IDs. Repack and obtain separate upload and spending approvals when switching from a test project to a full sequence. Resume by skipping only verified frames.

### Unreal Editor and packaged builds

Ask which input is available. Keep an editable `.uproject` on the user's workstation. A Machine needs an already packaged Linux x86-64 build. Neither path installs Unreal Editor.

**Local Movie Render Queue (MRQ).** Planning only requires a local `.uproject`, the expected absolute executable path and asset paths. To execute, use the user's licensed editor with the plugin enabled. On macOS, point to the executable inside `UnrealEditor.app/Contents/MacOS/`. Plan either a level sequence with a preset or a saved queue. Both examples work offline without launching the editor.

```bash
nan gpu machines unreal editor Hall.uproject --editor /opt/UE/Engine/Binaries/Linux/UnrealEditor --map /Game/Maps/Hall --sequence /Game/Seq/Shot.Shot --preset /Game/Presets/Film.Film --json
nan gpu machines unreal editor Hall.uproject --editor /opt/UE/Engine/Binaries/Linux/UnrealEditor --queue /Game/Queues/Hall.Hall --json
```

Check the proposed arguments privately. Only append `--execute` after explicit local execution approval for a trusted editor, project, plugins, preset and output path. The editor runs outside the Machines sandbox and can overwrite files. Verify logs, frame count, dimensions and image quality independently. Stop here for local MRQ.

**Hosted capture.** Check the packaged build can run offline with Vulkan, without an editor, prompts or a display. Use only a reviewed ZIP you have permission to share. Check the contents separately for credentials. Include one executable under `PROJECT/Binaries/Linux/`, its engine dependencies and cooked assets. Use no links and at most 32,768 entries and 3.5 GiB expanded. Start with a still if the build accepts `HighResShot`. This offline command prepares the launcher and project archive.

```bash
nan gpu machines unreal pack BUILD.zip --width 1920 --height 1080 --out project.tar --json
```

If Vulkan detects the GPU but device creation fails, check whether the build supports rasterization. Offer `--no-ray-tracing` at pack time to pass `-noraytracing` to the engine. Explain the visual change first. Keep the original archive, use a new plan and request a new quote. Never change rendering settings during a resume.

**Short clip.** For a build supporting `-DumpMovie` at a fixed time step, choose this alternative in a fresh directory. It captures 72 PNGs starting at zero in one rental. The entire clip must fit the output limit. Omit `--batch-frames`. The build controls the camera. This mode has no resume or Movie Render Queue.

```bash
nan gpu machines unreal pack BUILD.zip --mode movie --width 640 --height 360 --frames 72 --fps 24 --out project.tar --json
```

**Resumable sequence.** Require a build that handles `-NaNStartFrame=N`, `-NaNFrameCount=N`, `-NaNFPS=N`, `-NaNSeed=N` and `-NaNOutputDir=DIR`. It must write contiguous PNGs at the requested dimensions to `DIR/%08d.png` using absolute zero-based frame numbers. Keep the seed and timeline deterministic. A working still does not establish this contract. For a compatible build, choose this alternative in a fresh directory.

```bash
nan gpu machines unreal pack BUILD.zip --mode sequence --width 1920 --height 1080 --frames 120 --batch-frames 24 --fps 24 --seed 1 --out project.tar --json
```

Plan one rental per batch. At 24 fps the example spans five seconds over five rentals. Budget for repeated startup and transfers. Check the entire batch including its manifest fits both the checkpoint and output. Each nonfinal batch produces a checkpoint ZIP containing only that batch and its manifest. Save every batch locally. Keep the same packed bytes for all continuations.

All Unreal packing examples default to `medium-v1` with 1 GiB output and 256 MiB per checkpoint. For 4 GiB output and 1 GiB per checkpoint add `--storage large-v1` at pack time. Both profiles have a 4 GiB project limit and 16 GiB temporary scratch. The expanded build shares the 12 GiB RAM budget with the application. Match `--storage` on all quotes. Skip generic packing below for these archives. Save the `sha256` for upload and `plan` as `PLAN_SHA256` for verifying each batch.

## Check access for new hosted work

Follow **Establish access** in [the main skill](../SKILL.md) for CLI sign-in and credential safety. Before collecting hosted inputs, check this account privately.

```bash
nan gpu machines capabilities --json
```

Require exit zero, `version: 1`, `available: true`, the default `runtime: pytorch-v1` and compatible live limits. For Blender also require `blender-4.5-v1` in `runtimes`. For Unreal require `unreal-linux-v1` in `medium_storage.runtimes` or `large_storage.runtimes` for the chosen profile. If any requirement is missing, stop before upload, quote or launch. Never substitute PyTorch for Blender or Unreal, switch accounts or change job types. Check `max_active_rentals` when present. Machines, endpoints and isolated jobs share this limit, including rentals still stopping. Availability does not guarantee inventory or credit. Existing rentals still need monitoring and release verification.

## Prepare offline

For a custom Python or Blender project, stage just the selected files in a fresh private directory. Include a nonempty root `main.py`. Exclude secrets, private data, hidden files, links and virtual environments. Use up to 4,096 regular files and 512 MiB including tar headers. Keep each relative path within 100 ASCII bytes. Use letters, digits and underscores, with dots and hyphens allowed after the first character of each component.

```bash
nan gpu machines pack ./project --out project.tar --json
```

Keep the plaintext archive private and outside the input directory. Require `local_only: true`. Review the contents of every entry in `files`, the total `bytes` and `sha256`. Report a safe summary. Stop here for offline work. An external host can read code, inputs, checkpoints and results. Get explicit permission to share this exact project before uploading, even for a price check.

## Upload and quote

Datasets, program packages and Machine projects share 24 slots of 512 MiB per account, with at most 64 unexpired inputs. Each dataset or program package uses one full slot. Each Machine project counts at its declared size, capped at 512 MiB, even before the first part arrives. The account also allows at most eight unfinished uploads, three projects over 512 MiB and 128 GiB of storage including result reservations. On `job_storage_unavailable`, check for an approved interrupted transfer before requesting another upload. Never retry automatically.

Use `nan gpu storage status --json` with CLI 0.2.51+ to check shared capacity. Never delete files to unblock an upload. For a separate cleanup request, follow [Free GPU job storage](../SKILL.md#free-gpu-job-storage) and obtain explicit approval of the exact preview.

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

```bash
# Packaged Unreal build
nan gpu machines quote PROJECT_ID --minutes 120 --runtime unreal-linux-v1 --storage medium-v1 --json
```

- Require the reviewed digest, exact requested `runtime` and matching storage profile in the quote. Save all three with the quote ID for recovery. Show runtime, GPU, region, duration, `expires_at`, `hourly_micros` and total ceiling `max_micros` in EUR (1,000,000 micros per EUR). Use integer micros for spending decisions.
- The 15–480 minute service window includes staging and `collection_seconds`. Allow 780 seconds by default, 1,908 for medium and 6,516 for large. Use the actual quote to compute remaining time before staging deductions. A full 4 GiB project with a full checkpoint needs at least 109 minutes for medium or 199 for large. Add time for rendering and respect live limits. For `minutes_too_short` explain `min_minutes` and re-quote only within the user's instructions.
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

For Unreal use a fresh directory per batch. Download the output ZIP and verify it offline before requesting the next rental.

```bash
nan gpu machines output MACHINE_ID --out capture.zip --json
nan gpu machines unreal verify capture.zip --plan PLAN_SHA256 --json
```

Require `verified: true` and compare `result.json` with the requested settings. Inspect `frame.png` for a still. For the clip check frames 0–71 in one ZIP. For a sequence check `frames/%08d.png`, dimensions and continuity. Expect `start=0` then each `start` equal to the previous `next`. Stop at `next=total` with `complete: true` and confirm all earlier batches are present. Verify image quality separately and keep `engine.log` private. If interrupted before downloading the output, verify the confirmed checkpoint in place of `capture.zip` before resuming.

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

```bash
# Packaged Unreal sequence with another batch remaining
nan gpu machines quote PROJECT_ID --minutes 120 --runtime unreal-linux-v1 --storage medium-v1 --resume MACHINE_ID --json
```

Verify the quoted runtime, storage and project digest again. Check `checkpoint_sha256` against the intended confirmed checkpoint. Return to **Start once** for fresh approval. This is a new paid rental. There is no automatic replacement or process snapshot. Never use isolated Programs' `--recover` here.
