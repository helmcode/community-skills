---
name: nan-gpu
description: Use the NaN community CLI to price, launch and monitor dedicated GPU inference endpoints or managed GPU jobs, including training, LoRA fine-tuning, simulation, quantization, abliteration, checkpoint recovery and artifact downloads. Use for nan.builders Dedicated GPU requests. Shared inference and Helmcode enterprise use separate services.
---

# NaN Dedicated GPU

## Establish access

- Check `nan gpu --help` and `nan gpu status --json`. Use the official CLI and the intended account. If the API or portal host has an unexpected override, resolve it before sending credentials or data.
- For missing or expired sessions, use `nan auth login`. The user completes sign-in in their browser. For CLI approval, ask them to match the displayed code at [Dedicated GPU](https://cloud.nan.builders/gpu) > API Keys > CLI access. Approval ends at logout, session expiry or 24 hours, whichever comes first. It grants no top-up permission.
- Keep the session, tokens, unrelated deployments, private repository names and training records out of logs and replies. The browser handles Hugging Face credentials. Avoid reading local credentials or asking the user to paste keys.

## Choose a workload

Use an endpoint for interactive inference and a managed job for a finite computation with downloadable output. Jobs support fixed operations only. If asked for arbitrary code, containers or SSH, explain the limitation.

For inference, first run `nan gpu check OWNER/MODEL --json`. Repeat any `--lora OWNER/ADAPTER` or `--text-only` choice when quoting. Respect the supported context length and use `--context-length` or `--max-sequences` as needed.

For model jobs, choose a supported dense text model with Safetensors and `tokenizer.json`. Avoid pickle, remote code, prequantized, multimodal or mixture-of-experts checkpoints. The job quote checks eligibility. An inference check alone cannot establish job compatibility.

| Job | Inputs and expected result |
| --- | --- |
| `train` | Continue training all weights on text. Produces model weights. |
| `finetune` | Train a LoRA adapter on text. Retain the matching base revision. Serving it requires a separate deployment. |
| `quantize` | Produce INT8 tensors with scales. Check the included reconstruction notes before use. |
| `simulation` | Run Monte Carlo for 2D Brownian motion. Compare mean squared displacement at one second against four times the diffusion coefficient. |
| `abliterate` | Use paired prompts and an eligible non-reasoning Llama or Qwen2 chat model with untied embeddings. Review the report independently. Failed quality checks can prevent model export. |

Confirm authorization to share the file with a rented GPU before upload. For sensitive records, establish that sharing is permitted and minimize or redact them first. Validate locally without printing records. Use UTF-8 JSONL without a BOM, up to 8 MiB total and 64 KiB per line including the newline. Training takes up to 100,000 samples with one `{"text":"An example sentence."}` per line. Abliteration takes 128 to 512 `{"positive":"...","negative":"..."}` pairs with all prompts distinct after tokenization. Reject duplicate JSON keys, invalid Unicode and empty text. For training or fine-tuning, each scheduled example must encode to at least two tokens. When the matching tokenizer is available locally, check this before upload. Obtain consent before downloading a restricted tokenizer. For abliteration, exclude `<|` from prompts and keep them short enough for the chat markers to fit within the selected sequence length. The quote checks the pinned tokenizer for incompatible chat markers.

Before requesting launch approval, explain that the worker checks training token counts and paired prompt uniqueness and length after staging. A failed check can still incur startup charges. Use `nan gpu jobs upload FILE --json` and take `id` as DATA_ID.

## Compare quotes without spending

Pick only the relevant example. Replace the illustrative model and IDs with the requested inputs. Use `--minutes` from 5 to 120. Add `--region` for placement constraints. Choose interruptible `--spot` only if acceptable.

```bash
nan gpu quote Qwen/Qwen2.5-0.5B-Instruct --minutes 15 --region Europe --json
nan gpu jobs quote train Qwen/Qwen2.5-0.5B --data-id DATA_ID --steps 100 --sequence-length 512 --learning-rate 0.00001 --seed 7 --minutes 30 --json
nan gpu jobs quote finetune Qwen/Qwen2.5-0.5B-Instruct --data-id DATA_ID --rank 8 --steps 100 --seed 7 --minutes 30 --json
nan gpu jobs quote simulation --diffusion 0.25 --steps 100 --seed 7 --minutes 5 --json
nan gpu jobs quote quantize Qwen/Qwen2.5-0.5B --minutes 15 --json
nan gpu jobs quote abliterate OWNER/MODEL --data-id DATA_ID --minutes 60 --json
```

Filter `quotes` locally for eligible hardware, region, duration, interruption policy and `available_micros` from `nan gpu status --json`. Compare `max_cost_micros` as integers, with 1,000,000 micros per EUR. Present the relevant options with GPU count, region, Spot risk, expiry and maximum total including billable startup and release. A price inquiry ends here.

## Launch and follow through

- Launch only with explicit user approval covering the workload, selected terms and maximum EUR total. Browser access alone never authorizes spending. Obtain separate consent before adding `--accept-restricted` for sharing restricted weights or `--accept-unverified` for startup charges despite possible failure. Never increase a cap to make an offer fit.
- Pass the selected quote's `id` to `nan gpu launch QUOTE_ID --max-eur EUR --json` for inference or `nan gpu jobs launch QUOTE_ID --max-eur EUR --json` for a job. Use a decimal with at most six fractional digits. If expired, re-quote and review changed terms. If the response is lost or unreadable, billing may have started. Check `nan gpu status --json` for inference or `nan gpu jobs ls --json` for jobs before retrying the same quote ID. Never buy a replacement automatically.
- Record `deployment.id`. Poll `nan gpu status --json` or `nan gpu jobs show JOB_ID --json` at reasonable intervals until the requested milestone or failure. Report progress, cost and any remaining allocation. If a final stop is requested, run `nan gpu stop DEPLOYMENT_ID` or `nan gpu jobs stop JOB_ID` and verify release.
- For ready endpoints use model `dedicated/ENDPOINT_ID` from `endpoint_id` at `https://api.nan.builders/dedicated/v1`. New dedicated keys can call all current and future dedicated endpoints on the account. Legacy keys remain scoped and use the original model ID. Reuse an authorized key. Only on request, list metadata with `nan gpu keys ls`, create with `nan gpu keys create NAME --out PRIVATE_FILE` outside repositories, or revoke the specified key with `nan gpu keys revoke KEY_ID`. Never print the file.
- For jobs check `job_state`, `step`, `total` and `artifact_bytes`. When `job_state` is `done` and `artifact_bytes` is positive, download with `nan gpu jobs download JOB_ID --out result.tar` into a new private path. Treat the archive as untrusted. Inspect its file list and `report.json` without executing contents or extracting unsafe paths. Uploaded datasets, artifacts and checkpoints expire after 24 hours. Save required outputs promptly.

## Resume an interrupted job

Use `nan gpu jobs show JOB_ID --json`. A `job_state` of `failed` or `stopped` can still mean the GPU is being released. Wait until the rental’s `status` is `failed` or `stopped` and confirm `has_checkpoint` is true. Only training, fine-tuning and simulation support resume. The quote and launch check that the checkpoint and any dataset have over three hours left. The job’s `expires_at` is the rental deadline. Check whether a stated budget includes the previous charge. A checkpoint restores saved progress with the same settings. In-memory work since the save can be lost. Re-quote with the original kind and the prior job ID, omitting the model, dataset and settings. Obtain fresh approval before the new paid launch.

```bash
nan gpu jobs quote finetune --resume-from JOB_ID --minutes 30 --json
```
