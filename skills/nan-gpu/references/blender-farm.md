# Distribute independent Blender frames

Use `nan gpu machines farm --help` to check CLI support on Linux or macOS. A farm uses one detached Machine per frame range. For a single GPU with successive commands, use [reusable sessions](machine-sessions.md). For an existing farm, keep its original private directory and go to **Recover and verify**.

## Plan offline

Use a trusted Blender 4.5 scene with an active camera. Bake simulations, make linked data local and pack all fonts and textures. Frames must be independent. The launcher renders 8-bit RGB PNGs with Cycles CUDA. Automatic scripts and the sequencer are disabled. Keep sensitive data and local paths out of the scene. The scanner can miss hidden content. Do not execute the scene locally to inspect it.

Use a new private directory on a local disk. This example plans six seconds at 24 fps. No login, transfer or rental is needed for planning.

```bash
nan gpu machines farm plan studio.blend --first 1 --last 144 --workers 2 --width 1440 --height 810 --samples 64 --minutes 90 --out studio --json
```

For scenes that need only Blender and the Python standard library, offer this alternative plan. Use CLI 0.2.63+ throughout, including recovery. The optional `--lean` profile runs Blender 4.5.18 and its bundled Python 3.11 without PyTorch. Omit the flag for the original environment. Keep existing plans unchanged.

```bash
nan gpu machines farm plan studio.blend --lean --first 1 --last 144 --workers 2 --width 1440 --height 810 --samples 64 --minutes 90 --out studio-lean --json
```

For this alternative, use `studio-lean` instead of `studio` in subsequent commands. Check that the plan reports `runtime=blender-farm-4.5-v1`. The runtime is part of `plan_sha256`. `farm resume` keeps the planned runtime. Switching requires a new plan and fresh approval.

Check `plan_sha256`, `plan.scene_sha256`, each `plan.parts[].sha256` and the exact frame lists in `range.frames`. Expect 1 to 72 and 73 to 144 here. Review the packed scene and each generated archive. Use 1 to 4 workers. Each range must fit a 256 MiB checkpoint without compression. Reduce frames per range or resolution if needed. Stop here for offline planning.

## Agree on all ranges together

For hosted work, check `nan me --json`, `nan gpu status --json` and `nan gpu machines capabilities --json`. Require the intended account, `available=true`, `blender-4.5-v1` in `medium_storage.runtimes`, `medium-v1` storage, enough balance and room under `max_active_rentals`. Never switch accounts or change the runtime to bypass a mismatch.

For a lean plan, also require the top-level `blender_farm_runtime` to equal `blender-farm-4.5-v1`. Stop before uploading if support is missing. Check that each quote matches the planned runtime. Never substitute another profile automatically.

Ask only for missing decisions. Obtain **one approval** covering the entire plan before uploading or buying.

- Identify the runtime, plan digest, all reviewed archives, their ranges, the account, duration, resolution, sample count and permission to share the complete contents with external hosts. Each range is a separate rental. Confirm monitoring, verified download and any requested local assembly.
- Record the exact GPU, region, hourly cap per worker, total budget and latest purchase time. Start requests must be sent before the future RFC3339 timestamp with time zone. This deadline does not end running rentals.
- With CLI 0.2.59+ and `quote_filters=true`, the farm automatically sends the approved GPU and region for each search. On older servers the CLI checks both locally. On a mismatch or `machine_no_match`, stop new launches and collect already started ranges. Never relax the filters without approval.
- By default, require available balance and approved budget for all holds at the hourly cap, each `ceil(hourly_cap_micros × (minutes + 47) / 60)` including setup and release. At 750000 EUR micros per hour for 90 minutes, that is 1712500 per range and 3425000 (€3.425) for two. Holds may trigger automatic top-ups if enabled. Warn before approval and ask the user to check the portal if needed. Never enable or change top-ups.
- Use `--alternate-host` only with `alternate_host=true` and explicit permission for one immediate equivalent host change in the same country before each purchase, including sharing with either host. Otherwise omit the flag.

With CLI 0.2.62+, include explicit approval for `--shared-budget` in the same decision if the user wants to share the limit. Keep the exact hourly cap and total budget. For example, replace both price flags below with `--shared-budget --max-hourly-micros 900000 --budget-micros 3425000`. Rates of 600000 and 900000 micros per hour for 90 minutes give holds of 1370000 and 2055000 micros.

In shared mode, require available balance of at least the lower of the budget and the sum of holds at the hourly cap. The CLI multiplies the maximum hold in the first quote by the number of ranges before buying. It stops if this estimate exceeds the budget. Each quote must fit both the hourly cap and the remaining budget. Count each earlier rental's full quoted maximum even after settlement. Never add savings back to the budget.

If holds would prevent launch, suggest reducing `--minutes` at planning time only if measured timings allow it. Respect the 37-minute floor and any higher minimum for transfers and collection. Leave time for the render. Recheck the ranges and costs and obtain fresh approval for any new plan.

With CLI 0.2.62+, get explicit approval for optional waits such as `--quote-wait 30s`. The default is `0`. Wait only for quotes on later ranges after another rental has started. On `capacity_busy`, the CLI requests another quote every 5 seconds for up to the chosen interval (maximum `2m` per range), never past `--buy-before`. Existing rentals keep billing. Never infer the cause, wait on missing inventory or a changed offer, or repeat `start`.

If you use `--shared-budget` or `--quote-wait`, keep CLI 0.2.62+ for subsequent commands in the same directory. Earlier versions cannot read the purchase record with these options.

Replace `PLAN_SHA256`, `EMAIL`, `RFC3339_TIME` and all example limits with the exact approved values. Keep the CLI running until launch finishes. The CLI requests rentals one at a time. From 0.2.62, `bootstrap_slot_released=true` on the previous Machine lets the CLI request the next quote during setup. Without that signal it waits for `ready` or a terminal state. The provider handles one startup registration at a time. The Machine retains registration through any required driver reboot until verification succeeds. Warn that billable setup can overlap across rentals. The signal neither reserves another host nor guarantees simultaneous rendering. Never copy or edit the journal, launch from another client or retry a purchase automatically.

```bash
nan gpu machines farm start studio --approve PLAN_SHA256 --account EMAIL --gpu "RTX 3090" --region "North America" --max-hourly-micros 750000 --budget-micros 3425000 --buy-before RFC3339_TIME --accept-external --alternate-host --json
```

## Recover and verify

Ctrl+C interrupts the CLI. Existing rentals can continue billing even after an error on another range. During launch inspect `nan gpu machines list --json` if the directory is locked. For `farm_uncertain`, reconcile the original quote IDs and rental IDs before any further purchase. Absence from the recent list does not prove a failed purchase. Never start a duplicate. Stop a rental only with explicit permission for possible loss of progress.

Use the same account and directory after launch. Collect before the remote files expire, within 24 hours of each save.

```bash
nan gpu machines farm status studio --json
nan gpu machines farm wait studio --json
```

On `farm_offer_changed` or `farm_budget_exceeded`, the CLI stops before buying the affected range. Never raise a cap or relaunch automatically. Use `farm wait` to collect any ranges already started.

Never relaunch the farm automatically after `allocation_failed`. Run `farm wait` in the original directory to collect verified results from other ranges. Only after `settled=true` use `farm resume` to plan the missing frames.

Inspect each range in `parts`. If a result is damaged, `wait` checks the checkpoint and collects the other ranges. For `collection_error`, check local storage and repeat `wait` before paying for missing frames. A range marked `uncertain` can still be billing. Use its `quote_id` to reconcile the purchase. You can collect the other ranges, but `resume` stays blocked until the uncertainty is resolved.

Status does not fetch remote outputs. Wait checks settlement and verifies downloaded outputs and checkpoints. Inspect `parts`, `settled`, `complete`, `unverified` and `cost_micros` even after a successful exit. Confirm release for each rental with `nan gpu machines get MACHINE_ID --json` and check `billing_ended_at` if billed. Report costs across all attempts. Preserve the directory, receipts, archives and frames. Never execute downloaded content.

**If complete**, after `wait` verifies every frame, use the authorized local FFmpeg installation with libx264 and even pixel dimensions. Choose a new MP4 path. Assembly is offline.

```bash
nan gpu machines farm assemble studio --fps 24 --out studio.mp4 --json
```

**If incomplete**, require all previous rentals settled, investigate failures and use the exact original scene. Resume can download results and carry verified frames into a new directory. It only plans the missing frames and never purchases a rental.

```bash
nan gpu machines farm resume studio --scene studio.blend --out remaining --workers 2 --json
```

Review the new digest, ranges and limits. Get fresh approval for the new plan before any upload or spend. Use the new directory for the next launch, wait and assembly.
