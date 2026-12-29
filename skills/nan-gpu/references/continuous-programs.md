# Continuous isolated GPU programs

Use this workflow for a checkpoint-aware Python bundle or restricted Docker application. CLI 0.2.54+ supports an optional paid retry after a replacement fails isolation checks. Never add `--retry-isolation` by default. Get explicit approval for this policy before requesting it. For ordinary persistent recovery omit this option from both commands, expect no `retry_isolation` field and stop on a policy mismatch. Never send `--retry-isolation=false`.

## Prepare and quote

- Follow **Run an isolated GPU job** for access, offline preparation, size limits and data handling. Use `nan gpu jobs capabilities --json` and require the selected runtime to be available with an empty reason. A capability reason of `isolation_unavailable` always means STOP before upload. This differs from a running chain's `failure_code`.
- At startup read `/nan-resume.bin` as untrusted data. It is empty on the first run. Periodically write `NAN_CHECKPOINT_V1`, one space and standard base64 of 1 byte to 1 MiB of state to stdout, then a newline. Flush each line. Keep secrets out of checkpoints. Only the latest confirmed state survives. Make later work safe to repeat.
- Ask before uploading the exact reviewed bundle. Quoting uploads it to NaN. Use `--mode background` for a worker or `--mode http` on both commands for a private HTTP service listening on port 8080. Replace the placeholders with reviewed values.

```bash
nan gpu jobs isolated quote --python PRIVATE_DIR/job.json --mode background \
  --continuous --recover --persistent-recovery --retry-isolation --json
```

Verify the quote ID, expiry, SHA-256, runtime, mode, GPU, region, `"continuous":true`, `"recovery":"checkpoint"`, `"persistent_recovery":true` and `"retry_isolation":true` for this opt-in. If the requested acknowledgement is absent or different, STOP. Never silently change policy.

## Approve the purchase separately

Show the hourly rate (`hourly_micros`), first hold (`max_micros`, covering startup, 15 minutes and release) and proposed lifetime limit in EUR micros. Review automatic top-ups. Reservations renew every 15 minutes while funded. Every startup is billable, including failed attempts. Get separate explicit approval for the purchase, renewals, paid replacements and all three limits. With this retry policy `--max-total-micros` is mandatory at start, at least the first hold. It covers startup, renewals, replacements and release across the whole chain. It cannot be raised or removed.

```bash
nan gpu jobs isolated start QUOTE_ID --mode background \
  --continuous --recover --persistent-recovery --retry-isolation \
  --max-hourly-micros APPROVED_HOURLY --max-first-window-micros APPROVED_FIRST_HOLD \
  --max-total-micros APPROVED_TOTAL --json
```

Verify the same policy on the start receipt and confirm `max_total_micros` is positive and within the approved cap. If the receipt is missing, changed or uncertain, or the CLI reports `start_outcome_unknown` or `budget_conflict`, billing may already be active. Never repeat the purchase automatically. Match `quote_id` in `nan gpu jobs isolated list --json`, check the existing job and budget, and report uncertainty if unresolved.

## Monitor recovery

```bash
nan gpu jobs isolated get JOB_ID --json
nan gpu budget show PROGRAM_ID --json
```

Follow only each `replacement_id` with `get`. Use the root `program_id` for the budget or the original job ID if absent. Monitor `funded_until` and `checkpoint_at`. For HTTP services probe a safe health route before writes. A ready VM does not guarantee application readiness. Never replay an uncertain write automatically.

Only an automatic replacement carrying an authenticated checkpoint can pass it on after `failure_code` = `isolation_unavailable` before `ready` and before dispatch. NaN requires a confirmed purchase, verified release and credential cleanup. The failed VM never runs the program. Missing or invalid state, an uncertain purchase, validation failure on the initial VM or missing consent ends this recovery path.

The same three paid replacements per rolling 24 hours apply across the chain. After three, NaN waits for a slot. Check `recovery_retry_at` when available. Credit, capacity, original hourly and first hold limits, and remaining lifetime budget still apply. Never launch a second chain to bypass a wait. Only on an authorized stop use `nan gpu jobs isolated stop JOB_ID --json`. Poll through `stopping`. Confirm the last rental is `stopped` or `failed` with no successor and no funds reserved. Sum settled `cost_micros` once per rental.
