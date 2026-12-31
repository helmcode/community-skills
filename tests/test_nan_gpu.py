"""Exercise the examples against a nan binary and an isolated local API.

NAN_CLI_BINARY=/path/to/nan python3 tests/test_nan_gpu.py
"""
import base64
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import signal
import struct
import subprocess
import tarfile
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

SKILL = Path(__file__).resolve().parents[1] / "skills/nan-gpu/SKILL.md"
ID = "7c20d5b9-4add-4716-834b-eaab7f39a908"


JOB = b"#!/bin/sh\ntouch executed\n"


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def docker_fixture(root):
    """Write a minimal valid app-v1 Docker schema 2 layout and return its manifest digest."""
    def save(raw, media):
        key = digest(raw)
        path = root / "blobs" / "sha256" / key[7:]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        return {"mediaType": media, "size": len(raw), "digest": key}

    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        info = tarfile.TarInfo("app/job")
        info.mode = 0o755
        info.size = len(JOB)
        tar.addfile(info, io.BytesIO(JOB))
    layer = out.getvalue()
    layer_desc = save(gzip.compress(layer, mtime=0),
                      "application/vnd.docker.image.rootfs.diff.tar.gzip")
    config = {
        "os": "linux",
        "architecture": "amd64",
        "config": {"Entrypoint": ["/app/job"]},
        "rootfs": {"type": "layers", "diff_ids": [digest(layer)]},
    }
    config_desc = save(json.dumps(config).encode(),
                       "application/vnd.docker.container.image.v1+json")
    manifest = {
        "schemaVersion": 2,
        "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
        "config": config_desc,
        "layers": [layer_desc],
    }
    metadata = json.dumps(manifest).encode()
    return save(metadata, "")["digest"]


def expected_packet(manifest):
    """Build the exact app-v1 packet the CLI should upload for the fixture."""
    packet = bytearray(b"nan-app-v1\x00")
    packet.extend(bytes.fromhex(manifest.removeprefix("sha256:")))
    packet.extend(struct.pack(">H", 1))
    name = b"app/job"
    packet.extend(struct.pack(">HI", len(name), len(JOB)))
    packet.extend(name)
    packet.extend(JOB)
    return bytes(packet)


class API(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def request_gpu(self):
        if self.headers.get("Authorization") != "Bearer local-test":
            self.send_error(401)
            return
        data = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self.server.calls.append((self.path, data))
        if "/artifact?" in self.path:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.end_headers()
            self.wfile.write(b"abc")
            self.server.started.set()
            self.server.release.wait(timeout=5)
            return
        route = getattr(self.server, "route", None)
        response = route(self.path, data) if route else self.server.response
        self.send_response(200)
        binary = isinstance(response, bytes)
        self.send_header("Content-Type", "application/octet-stream" if binary else "application/json")
        self.end_headers()
        self.wfile.write(response if binary else json.dumps(response).encode())

    do_POST = do_GET = do_DELETE = do_PUT = request_gpu


class AgentGuide(unittest.TestCase):
    def test_long_chat_recovery(self):
        guide = SKILL.read_text()
        section = guide.partition("## Recover a long chat request\n")[2].split("\n## ", 1)[0]
        self.assertIn("POST https://api.nan.builders/dedicated/v1/chat/completions", section)
        example = json.loads(section.split("```json\n", 1)[1].split("```", 1)[0])
        self.assertEqual(example["model"], "dedicated/<endpoint_id>")
        self.assertTrue(example["messages"][0]["content"])
        self.assertIs(example["stream"], False)
        self.assertIs(example["nan_async"], True)
        self.assertEqual(example["nan_request_id"], "<fresh-uuidv7>")
        self.assertRegex(section, r"429 rate_limited.*502.*503 inference_unavailable.*503 unavailable.*back off.*same ID")
        for term in ("dedicated GPU account key", "lowercase UUIDv7", "256 KiB", "360 KiB",
                     "HTTP 202", "Retry-After", "same key", "identical bytes", "ten minutes",
                     "request_outcome_unknown", "HTTP 424", "Never automatically",
                     "45 seconds", "HTTP 200", "error.code", "error.reason",
                     "GET /api/gpu", "generation_health", "degraded"):
            self.assertIn(term, section)

    def test_single_gpu_adapter_workflow(self):
        guide = SKILL.read_text()
        self.assertIn("0.2.23+", guide)
        self.assertIn("single-GPU", guide.split("---", 2)[1])
        for title, required in {
            "Prepare assistant-only conversations": (
                "--revision COMMIT_SHA", "--format chatml", "--validation", "llama3", "gemma",
                "tokenizer.json", "python3 -I", "--use-hf-token", "10,000", "16 validation",
                "32 to 2,048", "8 MiB", "64 KiB", "assistant_spans", "supervised_tokens",
                "tokenizer_revision", "written: false", "before uploading", "held-out", "end-of-turn"),
            "Serve a managed LoRA": (
                "--lora-job JOB_ID", "--engine vllm", "finetune", "restricted",
                "lora.revision", "original base", "expired", "lora_mismatch"),
            "Compare on one GPU": (
                "--paired ENDPOINT_UUID", "prefix caching", "single-GPU", "--send-messages",
                "permission", "private", "dedicated/ENDPOINT_UUID:base", "comparison_id",
                "rental_id", "base_revision", "adapter_revision", "execution_id",
                "comparison_evidence_mismatch", "leaves the rental running", "request_rejected", "response_unreadable"),
            "Reconcile a paired rental": (
                "comparison-cost --summary", "pending", "shared", "settled", "requests",
                "rental_requests", "complete", "startup", "release", "numerator_micros",
                "denominator", "average_per_valid", "average_per_100_valid", "average_per_pair"),
        }.items():
            section = guide.partition("## " + title)[2].split("\n## ", 1)[0]
            self.assertTrue(section, title)
            for term in required:
                self.assertIn(term, section, f"{title} missing {term}")
        self.assertIn("--paired", (SKILL.parents[2] / "README.md").read_text())

    def test_pairing_settings_checked_before_launch(self):
        guide = SKILL.read_text()
        serve = guide.split("## Serve a managed LoRA", 1)[1].split("\n## ", 1)[0]
        before, after = serve.split("nan gpu quote OWNER/MODEL", 1)
        for setting in ("--paired", "Advanced settings", "Memory and caching",
                        "Prefix caching", "Off", "enable_prefix_caching", "omitted"):
            self.assertIn(setting, before)
        for term in ("Before launch", "gpu_count", "inference_engine", "vllm",
                     "engine_config.enable_prefix_caching", "boolean", "false",
                     "missing", "true", "do not launch"):
            self.assertIn(term, after)
        compare = guide.split("## Compare on one GPU", 1)[1].split("\n## ", 1)[0]
        before_send = compare.split("nan gpu compare --paired", 1)[0]
        self.assertIn("nan gpu status --json", before_send)
        self.assertIn("engine_config.enable_prefix_caching", before_send)
        self.assertIn("Serve a managed LoRA", before_send)
        preparation = guide.split("## Prepare assistant-only conversations", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Never print the file", preparation)

    def test_isolated_hub_scripts_and_plan_authorization(self):
        guide = SKILL.read_text()
        for term in ("nan gpu jobs prepare-hf", "source_sha256", "review_required",
                     "bundle_written", "--repo-type", "uploaded: false", "executed: false",
                     "nan gpu jobs plan enable ROOT_ID", "--max-segments", "--until",
                     "nan gpu jobs plan show ROOT_ID --json", "spent_micros",
                     "nan gpu jobs plan cancel ROOT_ID --confirm", "future purchases",
                     "includes the original rental", "0.2.22"):
            self.assertIn(term, guide)


    def test_checkpoint_and_dataset_consent(self):
        guide = SKILL.read_text()
        recovery = guide.split("## Resume an interrupted job")[1]
        for field in ("checkpoint_step", "checkpoint_at", "checkpoint_lag_steps",
                      "checkpoint_status", "checkpoint_expires_at", "restored_step",
                      "optimizer_restored", "restored_fingerprint", "replayed_steps",
                      "cumulative_cost_micros", "checkpoint_too_old",
                      "checkpoint_already_resumed", "--allow-stale-checkpoint",
                      "--min-checkpoint-step 1017"):
            self.assertIn(field, recovery)
        for field in ("--send-messages", "--max-failures", "--key-file",
                      "--include-answers", "--use-hf-token", "HF_TOKEN",
                      "nan gpu jobs import-hf", "nan gpu compare", "by_task"):
            self.assertIn(field, guide)


    def test_select_an_engine_before_access(self):
        guide = SKILL.read_text()
        intro = guide.split("## Inspect an image offline")[0]
        self.assertIn("nan gpu engines --json", intro)
        for term in ("#inference-engines", "0.2.20", "GGUF", "vLLM", "llama.cpp",
                     "Transformers", "LoRA", "supports_images", "remote_code",
                     "Never enable `trust_remote_code`", "public", "private", "no login",
                     "remote_code: false", "schema_version", "GGUF with LoRA"):
            self.assertIn(term, intro)
        self.assertIn("nan gpu engines", (SKILL.parents[2] / "README.md").read_text())

    def test_inference_selection(self):
        guide = SKILL.read_text()
        for term in (":Q4_K_M", "--engine llama_cpp", "--engine transformers",
                     "suggested_base_model", "validation_status", "requires_consent",
                     "quantization_unavailable", "--quantization Q4_K_M"):
            self.assertIn(term, guide)

    def test_local_preparation_precedes_access(self):
        guide = SKILL.read_text()
        local = guide.split("## Establish access", 1)[0]
        for term in ("prepare-python", "0.2.12", "local_only", "sha256", "plaintext",
                     "256 KiB", "1 MiB", "2 MiB", "Never upload", "no GPU",
                     "invalid_source", "invalid_input", "bundle_too_large", "prepare_write_failed"):
            self.assertIn(term, local)
        self.assertNotIn("nan gpu status", local)
        self.assertNotIn("nan auth login", local)

    def test_browser_login_and_spend_controls(self):
        guide = SKILL.read_text()
        access = guide.split("## Establish access", 1)[1].split("## ", 1)[0]
        for phrase in ("nan auth login", "nan gpu status --json", "revoked", "read access"):
            self.assertIn(phrase, access)
        for obsolete in ("CLI access", "24 hours", "match the displayed code"):
            self.assertNotIn(obsolete, access)
        for phrase in ("explicit user approval", "fresh quote", "--max-eur", "--accept-restricted",
                       "--accept-unverified", "Never buy a replacement automatically"):
            self.assertIn(phrase, guide)

    def test_sparse_text_training(self):
        guide = SKILL.read_text()
        self.assertNotIn("multimodal or mixture-of-experts checkpoints", guide)
        for keyword in ("name: nan-gpu", "Never round", "--max-eur 2.375", "4,5 €", "4.5", "Qwen4-35B-A3B", "MoE", "all experts", "training_checkpoint_too_large",
                        "job_model_too_large", "text only", "128 GiB", "64 GiB"):
            self.assertIn(keyword, guide)

    def test_account_capabilities_do_not_authorize_custom_execution(self):
        text = SKILL.read_text()
        local = text.split("## Inspect an image offline", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("nan auth", local)
        self.assertIn("across all layers", local)
        self.assertIn("Skip this section for offline Python preparation, `check-image` and `check-tensor`", text)
        for keyword in ("0.2.14", "app-v1", "--digest", "linux/amd64", "local_only",
                        "hosted_execution", "64 MiB", "/app/job", "CUDA", "USTAR"):
            self.assertIn(keyword, local)
        discovery = text.split("## Check hosted job support", 1)[1].split("\n## ", 1)[0]
        self.assertIn("STOP before collecting data, uploading or quoting", discovery)
        self.assertIn("Existing managed capabilities", discovery)
        for keyword in ("managed.available", "managed.spot", "managed.on_demand", "nan gpu jobs capabilities --json", "managed.kinds", "isolation_unavailable",
                        "python.available", "docker.available", "Do not upload", "STOP", "0.2.16", 'reason` equal to `""'):
            self.assertIn(keyword, discovery)
        self.assertNotIn("always STOP regardless of the response", discovery)
        self.assertNotIn("has no hosted launch command", discovery)

    def test_tutorials_and_account_limits(self):
        guide = SKILL.read_text()
        for path in ("dedicated-gpu", "dedicated-gpu-training", "dedicated-gpu-quantization",
                     "dedicated-gpu-abliteration", "dedicated-gpu-simulation", "cli#nan-gpu",
                     "cli-gpu#run-an-isolated-python-or-docker-job", "api#tag/dedicated-gpu"):
            self.assertIn(f"(https://nan.builders/docs/{path})", guide)
        for term in ("10 active dedicated keys", "24 datasets", "result upload",
                     "Release GPU", "msd_ci95", "verified_kl", "quantized_matrices"):
            self.assertIn(term, guide)

    def test_isolated_release_recovery_and_docker(self):
        section = SKILL.read_text().split("## Run an isolated GPU job", 1)[1].split("\n## ", 1)[0]
        for term in ("five shared slots", "no Spot", "24 hours", "0600", "absence cannot prove",
                     "still uncertain", "manifest digest", "packed bundle", "runtime", "docker.available",
                     "isolated quote --image DIRECTORY --digest sha256:HEX --json"):
            self.assertIn(term, section)

    def test_isolated_jobs_contract(self):
        guide = SKILL.read_text()
        front = guide.split("---", 2)[1]
        self.assertIn("isolated", front.lower())
        for obsolete in (
            "Hosted Python execution and custom Docker images are unavailable",
            "This CLI has no hosted launch command for either",
            "For arbitrary Python or a custom image, always STOP regardless of the response",
            "If asked for arbitrary code, containers or SSH, explain the limitation",
            "Jobs support fixed operations only.",
        ):
            self.assertNotIn(obsolete, guide)
        access = guide.split("## Establish access", 1)[1].split("## ", 1)[0]
        self.assertIn("0.2.16", access)
        section = guide.split("## Run an isolated GPU job", 1)[1].split("\n## ", 1)[0].lower()
        for phrase in (
            "cli-only", "live cli entitlement and session", "browser sessions and dedicated api keys",
            "0.2.16", "available: true", '`reason` equal to `""`', "existing managed capabilities",
            "one external on-demand", "one gpu", "no ssh", "no network",
            "hardware availability varies", "do not name the underlying infrastructure provider",
            "cheapest checked", "on-demand vm",
            "45 minutes", "separate 5 minute service allowance", "5 minutes", "120 seconds",
            "startup", "billed even for failures", "unused credit", "confirmed release",
            "70 seconds", "program itself runs for at most 70 seconds",
            "timeout_seconds", "program's stdout is saved as the result", "1 mib",
            "256 kib", "utf-8", "2 mib", "no physical erasure guarantee", "vm destruction",
            "no-store", "decoded bundle bytes", "nan monitoring", "non-sensitive",
            "no automatic charge retries", "never retry a purchase",
            "torch with cuda", "output_bytes` 28", "hashlib",
            "--max-micros", "approved_max_micros", "quote_id", "hourly_micros",
            "max_micros", "expires_at", "0,342000 eur", "rejected",
            "fresh quote", "fresh approval", "without reserving", "before that upload",
            "explicit human approval", "explicit confirmation", "explicit user approval",
            "check-image", "app-v1", "linux/amd64", "registry links", "dockerfile",
            "queued", "provisioning", "ready", "stopping", "stopped", "failed",
            "pending", "confirms release", "failure_code", "cost_micros", "output_ready",
            "output_bytes", "output_b64", "sha256", "never renders", "new file",
            "untrusted", "newest 50", "nonempty `reason`",
            "nan gpu jobs capabilities --json", "nan gpu jobs prepare-python",
            "nan gpu jobs isolated quote --python", "nan gpu jobs isolated start",
            "nan gpu jobs isolated list", "nan gpu jobs isolated get",
            "nan gpu jobs isolated stop", "nan gpu jobs isolated output", "--out new_file",
            "replay", "exact quote id", "exact accepted quote id", "same approved", "start_outcome_unknown",
            "existing managed capabilities are unaffected",
        ):
            self.assertIn(phrase, section)
        for obsolete in ("gvisor", "encrypted", "24h", "five-rental",
                         "one isolated rental per account", "no automatic replay",
                         "reserved service window"):
            self.assertNotIn(obsolete, section)
        for provider in ("AWS", "Amazon", "Google Cloud", "GCP", "Azure", "RunPod",
                         "Lambda Labs", "Vast.ai", "CoreWeave", "Hetzner", "Oracle Cloud"):
            self.assertNotIn(provider, guide)

    def test_isolated_fenced_commands_are_guarded(self):
        guide = SKILL.read_text()
        section = guide.split("## Run an isolated GPU job", 1)[1].split("\n## ", 1)[0]
        blocks = section.split("```bash\n")[1:]
        commands = [shlex.split(line.strip())
                    for block in blocks
                    for line in block.split("```", 1)[0].splitlines()
                    if line.strip() and not line.strip().startswith("#")]
        starts = [c for c in commands
                  if c[:5] == ["nan", "gpu", "jobs", "isolated", "start"]]
        self.assertEqual(len(starts), 1)
        start = starts[0]
        cap = start[start.index("--max-micros") + 1]
        self.assertEqual(cap, "APPROVED_MAX_MICROS")
        self.assertNotRegex(" ".join(start), r"--max-micros\s+\d+")
        for command in commands:
            if command[:5] == ["nan", "gpu", "jobs", "isolated", "stop"]:
                self.assertEqual(len([c for c in commands if c[:5] == command[:5]]), 1)
        def step(command):
            if command[:4] == ["nan", "gpu", "jobs", "isolated"]:
                return command[4]
            return command[3]

        self.assertEqual([step(c) for c in commands],
                         ["capabilities", "prepare-python", "quote", "start",
                          "get", "output", "get", "stop", "get"])
        self.assertEqual(len(blocks), 2)
        self.assertNotIn("isolated stop", blocks[0].split("```", 1)[0])
        self.assertIn("cost_micros", blocks[0].split("```", 1)[0])
        self.assertIn("isolated stop", blocks[1])

    def test_isolated_blocked_runtime_guidance(self):
        section = SKILL.read_text().split("## Run an isolated GPU job", 1)[1].split("\n## ", 1)[0].lower()
        self.assertNotIn("otherwise stop before uploading", section)
        self.assertIn("on any missing value, old version or ambiguity, stop before uploading", section)
        self.assertIn("a false runtime reports the legacy `isolation_unavailable`", section)
        self.assertIn("does not authorize uploading source, an image, a bundle or supporting data or requesting a rental", section)
        self.assertIn("a nonempty `reason` with `available: true`", section)
        self.assertIn("stop", section)

    def test_sample_output_expectation(self):
        guide = SKILL.read_text()
        self.assertIn('torch.tensor([[1, 2], [3, 4]], dtype=torch.float32, device="cuda")', guide)
        self.assertIn("print((a @ a).cpu().tolist())", guide)
        a = [[1., 2.], [3., 4.]]
        matrix = [[sum(x*y for x,y in zip(row,col)) for col in zip(*a)] for row in a]
        sample = (str(matrix) + "\n").encode()
        self.assertIn(f"`{matrix}` with a trailing newline", guide)
        self.assertIn("against the CLI receipt", guide)
        digest = hashlib.sha256(sample).hexdigest()
        self.assertIn(f"`output_bytes` {len(sample)}", guide)
        self.assertIn(f"`sha256` `{digest}`", guide)
        self.assertIn("hashlib", guide)

    def test_shared_input_limits_before_upload(self):
        skill = SKILL.read_text().split("nan gpu jobs upload FILE", 1)[0]
        machines = (SKILL.parent / "references/machines.md").read_text().split("nan gpu machines upload ", 1)[0]
        for name, text in (("jobs", skill), ("machines", machines)):
            with self.subTest(guide=name):
                limits = text.partition("24 slots of 512 MiB")[2].split("\n\n", 1)[0]
                for term in ("64 unexpired inputs", "dataset or program", "one full slot",
                             "declared size", "capped at 512 MiB", "eight unfinished",
                             "three projects over 512 MiB", "128 GiB", "reservations"):
                    self.assertIn(term, limits)
        self.assertIn("two 256 MiB projects", skill)

    def test_dataset_quota_before_quote(self):
        guide = SKILL.read_text()
        upload = guide.split("On `nan gpu jobs upload`", 1)[-1].split("\n- ", 1)[0]
        self.assertIn("On `nan gpu jobs upload`", guide)
        for term in ("409", "503", "job_storage_unavailable", "failure_reason",
                     "dataset_limit", "upload_limit", "file_limit", "storage_limit",
                     "next_expiry_at", "not a guarantee", "never resend automatically",
                     "--data-id", "more than three hours", "0.2.48", "0.2.49",
                     "If the reason is missing", "saved `id`", "approval"):
            self.assertIn(term, upload)
        self.assertNotIn("24 unexpired inputs", upload)

    def test_continuous_recovery_consent(self):
        guide = SKILL.read_text()
        section = guide.partition("## Recover a continuous program\n")[2].split("\n## ", 1)[0]
        self.assertIn("references/continuous-programs.md", section)
        self.assertIn("--retry-isolation", section)
        self.assertNotIn("Treat `isolation_unavailable` as unavailable and stop", guide)
        instruction = next(line for line in guide.splitlines() if line.startswith("- For continuous programs, on"))
        for term in ("start_outcome_unknown", "isolation_unavailable", "references/continuous-programs.md",
                     "replacement_id", "recovery_retry_at", "budget", "Never repeat"):
            self.assertIn(term, instruction)
        ref = (SKILL.parent / "references/continuous-programs.md").read_text()
        for term in ("0.2.54", "explicit approval", "authenticated checkpoint", "isolation_unavailable",
                     "verified release", "credential cleanup", "rolling 24 hours", '"retry_isolation":true',
                     "start_outcome_unknown", "replacement_id", "recovery_retry_at", "checkpoint_at",
                     "nan gpu budget show PROGRAM_ID --json", "NAN_CHECKPOINT_V1", "/nan-resume.bin"):
            self.assertIn(term, ref)
        lines = ref.replace("\\\n", " ").splitlines()
        for action in ("quote", "start"):
            commands = [shlex.split(line) for line in lines if line.startswith("nan gpu jobs isolated " + action + " ")]
            self.assertEqual(len(commands), 1)
            for flag in ("--continuous", "--recover", "--persistent-recovery", "--retry-isolation", "--json"):
                self.assertIn(flag, commands[0])
            for cap in ("hourly", "first-window", "total"):
                self.assertEqual(f"--max-{cap}-micros" in commands[0], action == "start")

    def test_storage_consent(self):
        guide = SKILL.read_text()
        section = guide.partition("## Free GPU job storage\n")[2].split("\n## ", 1)[0]
        self.assertIn("Free GPU job storage", guide.split("On `nan gpu jobs upload`", 1)[1])
        for term in ("nan gpu storage status --json", "nan gpu storage ls --json",
                     "protected_reason", "cleanable", "account-wide", "checkpoints",
                     "irreversible", "Never delete automatically", "storage_selection_changed",
                     "storage_file_protected", "never retry", "fresh approval"):
            self.assertIn(term, section)
        consent = section.index("explicit approval")
        for command in ("rm FILE_ID", "clean"):
            self.assertLess(section.index(f"nan gpu storage {command} --dry-run --json"), consent)
            self.assertGreater(section.index(f"nan gpu storage {command} --confirm TOKEN --json"), consent)
        self.assertNotIn("--yes", section)

    def test_agent_contract(self):
        guide = SKILL.read_text()
        for term in ("stderr", "launch_outcome_unknown", "key_outcome_unknown",
                     "key_not_saved", "job_storage_unavailable", "price_changed",
                     "allocation_failed", "billing_started_at", "billing_ended_at",
                     "failure", "startup_seconds", "release_seconds", "hourly_micros",
                     "gpu_count", "expires_at", "keys[]", "deployments[]", "jobs[]",
                     "quotes[]", "PEFT", "BLOOM", "Llama"):
            self.assertIn(term, guide)
        for phrase in ("Never revoke by name alone", "Do not retry blindly",
                       "Never add consent flags by default", "Do not delete user files",
                       "set -o pipefail", "Never inspect or bypass", "compatibility"):
            self.assertIn(phrase, guide)
        readme = (SKILL.parents[2] / "README.md").read_text()
        self.assertIn("any agent", readme)
        self.assertIn("shell commands", readme)
        self.assertIn("nan-gpu/SKILL.md", readme)

    def test_independent_consent_flags(self):
        guide = SKILL.read_text().split("## Launch and follow through", 1)[1]
        self.assertIn("| `compatibility` | `requires_consent` | `restricted` |", guide)
        self.assertIn("Treat an absent `restricted` as `false`", guide)
        self.assertIn("Stop if", guide)
        rows = [line for line in guide.splitlines()
                if line.startswith(("| `verified`", "| `unverified`"))]
        self.assertEqual(len(rows), 4)
        for compatibility in ("verified", "unverified"):
            unverified = compatibility == "unverified"
            for restricted in (True, False):
                prefix = f"| `{compatibility}` | `{json.dumps(unverified)}` | `{json.dumps(restricted)}` |"
                matches = [line for line in rows if line.startswith(prefix)]
                self.assertEqual(len(matches), 1, prefix)
                self.assertEqual("--accept-restricted" in matches[0], restricted)
                self.assertEqual("--accept-unverified" in matches[0], unverified)

    def test_publish_wait_contract(self):
        guide = SKILL.read_text()
        access = guide.split("## Establish access", 1)[1].split("## ", 1)[0]
        self.assertIn("0.2.11", access)
        publish = guide.split("## Optional private publication", 1)[1].split("## ", 1)[0]
        for phrase in (
            "nan gpu jobs publish JOB_ID --wait --private-repo OWNER/NEW_NAME --confirm --json",
            "explicit authorization for the job and destination",
            "HF_TOKEN", "local environment", "3 hours", "duplicate submissions",
            "does not stop the rental", "job_state=done", "artifact_bytes",
            "publication_not_started", "without human review", "shorter timeout",
        ):
            self.assertIn(phrase, publish)
        self.assertIn("102 checks", guide)
        self.assertIn("step 57", guide)
        self.assertIn("upload_bytes", guide)

    def test_funding_cutoff_contract(self):
        guide = SKILL.read_text()
        section = guide.split("## Funding cutoff", 1)[1].split("\n## ", 1)[0]
        for phrase in (
            "spendable balance", "credit is already held", "existing funded window continues",
            "renews in 15-minute windows", "pauses at the funded deadline",
            "refund", "payment dispute", "negative", "account-wide", "timed endpoints",
            "jobs", "pending Spot replacement", "no automatic recovery", "new quote",
            "verified settlement", "fresh approval", "do not retry automatically",
        ):
            self.assertIn(phrase, section)
        self.assertNotIn("nan gpu launch", section)
        self.assertIn("available_micros", section)

    def test_baseline_evaluation_stop_reasons(self):
        guide = SKILL.read_text()
        section = guide.split("## Monitor paired evaluation and transfers", 1)[1].split("\n## ", 1)[0]
        for phrase in (
            "baseline_insufficient_refusals", "baseline_truncated",
            "too few original replies", "hit the generation limit", "separate stop reasons", "no artifact", "no quality claim",
            "no blind paid retries",
        ):
            self.assertIn(phrase, section)

    def test_simulation_and_portal_scope(self):
        guide = SKILL.read_text()
        simulation = next(line for line in guide.splitlines() if line.startswith("| `simulation`"))
        for term in ("2D Brownian", "65,536", "final positions", "one second", "4D", "95%"):
            self.assertIn(term, simulation)
        for term in ("auto-recharge", "pause", "resume", "automatic Spot recovery", "vLLM"):
            self.assertIn(term, guide)
        self.assertIn("`nan gpu keys revoke KEY_ID --endpoint ENDPOINT_ID`", guide)

    def test_project_install_and_invocation(self):
        guide = (SKILL.parents[2] / "README.md").read_text()
        path = SKILL.parent.relative_to(SKILL.parents[2])
        source = f"https://github.com/helmcode/community-skills/tree/main/{path}"
        installs = [line for line in guide.splitlines() if line.startswith("npx skills add ")]
        self.assertEqual(installs, [f"npx skills add {source}"])
        for term in ("Select your agent", "project scope", "skills/nan-gpu", "references/",
                     "Use nan-gpu", "nan gpu --help", "nan gpu status --json"):
            self.assertIn(term, guide)
        for doc in (guide, SKILL.read_text(), (SKILL.parent / "references/machines.md").read_text()):
            self.assertNotRegex(doc, r"(?i)\b(codex|claude|hermes|pi|omp)\b")


@unittest.skipUnless(os.environ.get("NAN_CLI_BINARY"), "requires a local nan binary")
class CLIHarness(unittest.TestCase):
    def setUp(self):
        self.binary = str(Path(os.environ["NAN_CLI_BINARY"]).resolve(strict=True))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        config = self.home / ".config/nan"
        config.mkdir(parents=True)
        (config / "session.json").write_text('{"token":"local-test"}')
        self.server = self.enterContext(HTTPServer(("127.0.0.1", 0), API))
        self.server.calls = []
        worker = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01})
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.server.shutdown)

    def environment(self):
        host = f"http://127.0.0.1:{self.server.server_port}"
        return {"HOME": str(self.home), "USERPROFILE": str(self.home),
                "NAN_API_URL": host, "NAN_APP_URL": host, "NAN_INFERENCE_URL": host,
                "NAN_TOKEN": "nan_pat_must_not_be_used_for_gpu",
                "NAN_TELEMETRY": "0", "DO_NOT_TRACK": "1", "NAN_NO_UPDATE_CHECK": "1"}

    def invoke(self, argv):
        self.assertEqual(argv[:2], ["nan", "gpu"])
        return subprocess.run(
            [self.binary, *argv[1:]], cwd=self.home, timeout=5,
            capture_output=True, text=True, check=False, env=self.environment(),
        )


class StorageExamples(CLIHarness):
    def test_preview_and_confirm_only_the_same_selection(self):
        section = SKILL.read_text().partition("## Free GPU job storage\n")[2].split("\n## ", 1)[0]
        token = "ab" * 32
        item = {"id": ID, "job_id": "124dbbf0-e2f3-4ee7-903c-5318feeddffe", "kind": "artifact",
                "size_bytes": 150, "complete": True, "cleanable": True,
                "created_at": "2026-12-27T12:05:00Z", "expires_at": "2026-12-28T12:05:00Z"}
        for action in ("rm", "clean"):
            examples = [shlex.split(part) for part in section.split("`")
                        if part.startswith(f"nan gpu storage {action} ") and "--json" in part]
            self.assertEqual(len(examples), 2)
            for preview, argv in zip((True, False), examples):
                reply = {"files": [item], "count": 1, "bytes": 150, "dry_run": preview}
                body = {"dry_run": preview}
                if action == "rm":
                    body["id"] = ID
                if preview:
                    reply["confirmation"] = token
                else:
                    body["confirm"] = token
                self.server.response = reply
                self.server.calls.clear()
                result = self.invoke([{"FILE_ID": ID, "TOKEN": token}.get(arg, arg) for arg in argv])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), reply)
                self.assertEqual(len(self.server.calls), 1)
                path, data = self.server.calls[0]
                self.assertEqual(path, f"/api/gpu/storage/{action}")
                self.assertEqual(json.loads(data), body)


def machine_examples():
    guide = (SKILL.parent / "references/machines.md").read_text()
    return [shlex.split(line) for line in guide.splitlines()
            if line.startswith("nan gpu machines ")]


SESSION_GUIDE = SKILL.parent / "references/machine-sessions.md"
MACHINE_GUIDE = SKILL.parent / "references/machines.md"


def machine_caps():
    return {"version": 1, "available": True, "runtime": "pytorch-v1", "min_minutes": 15,
            "max_minutes": 480, "part_bytes": 8 << 20, "project_bytes": 512 << 20,
            "output_bytes": 512 << 20, "checkpoint_bytes": 128 << 20, "alternate_host": True,
            "sessions": {"version": 1, "available": True, "runtimes": ["pytorch-v1"],
                         "snapshot_bytes": 128 << 20, "retention_days": 30, "idle_seconds": 900,
                         "quick_idle_seconds": 600, "capture_reserve_seconds": 840}}


FARM_GUIDE = SKILL.parent / "references/blender-farm.md"


class FarmGuide(unittest.TestCase):
    def test_lean_farm_requires_explicit_runtime_support_and_preserves_approval_scope(self):
        before, after = FARM_GUIDE.read_text().split("nan gpu machines farm start ")
        for term in ("0.2.63", "--lean", "blender_farm_runtime", "blender-farm-4.5-v1",
                     "Blender 4.5.18", "Python 3.11", "without PyTorch", "driver reboot"):
            self.assertIn(term, before)
        self.assertRegex(before, r"farm resume.*keeps.*runtime")
        self.assertRegex(before, r"new plan.*approval")
        self.assertNotIn("--lean", after.splitlines()[0])

    def test_shared_budget_is_optional_and_prices_each_range_before_purchase(self):
        before, after = FARM_GUIDE.read_text().split("nan gpu machines farm start ")
        self.assertIn("--shared-budget --max-hourly-micros 900000 --budget-micros 3425000", before)
        holds = [(rate * (90 + 47) + 59) // 60 for rate in (600000, 900000)]
        for hold in (*holds, sum(holds)):
            self.assertIn(str(hold), before)
        self.assertRegex(before, r"first quote.*ranges")
        self.assertRegex(before, r"savings.*budget")
        self.assertRegex(before, r"explicit approval.*--shared-budget")
        self.assertNotIn("--shared-budget", after.splitlines()[0])
        self.assertIn("bootstrap_slot_released=true", before)
        self.assertRegex(before, r"Without that signal.*ready")
        self.assertIn("billable setup", before)
        self.assertRegex(after, r"farm_offer_changed.*farm_budget_exceeded.*farm wait")

    def test_optional_wait_only_for_busy_quotes_on_later_ranges(self):
        before, after = FARM_GUIDE.read_text().split("nan gpu machines farm start ")
        for term in ("--quote-wait 30s", "capacity_busy", "2m", "--buy-before", "5 s",
                     "37", "--minutes", "keep billing", "same directory"):
            self.assertIn(term, before)
        self.assertRegex(before, r"explicit approval.*--quote-wait 30s")
        self.assertRegex(before, r"default.*0.*only.*later ranges")
        self.assertRegex(before, r"--shared-budget.*--quote-wait.*0\.2\.62.*same directory")
        self.assertRegex(before, r"2m.*per range")
        self.assertNotIn("--quote-wait", after.splitlines()[0])

    def test_unconfirmed_allocation_requires_settlement_before_recovery(self):
        for doc, terms in (
            (MACHINE_GUIDE, ("get MACHINE_ID", "stopping", "stopped", "failed", "cost_micros")),
            (SESSION_GUIDE, ("sessions get RENTAL_ID", "--until settled", "held_micros=0",
                             "cost_micros", "resumable=true", "verified snapshot")),
            (FARM_GUIDE, ("farm wait", "settled=true", "farm resume", "missing frames")),
        ):
            with self.subTest(doc=doc.name):
                notice = next((p for p in doc.read_text().split("\n\n") if "`allocation_failed`" in p), "")
                for term in (*terms, "Never"):
                    self.assertIn(term, notice)

    def test_grouped_approval_before_any_purchase_and_recovery(self):
        description = SKILL.read_text().split("description: ", 1)[1].splitlines()[0]
        self.assertLessEqual(len(description), 1024)
        self.assertIn("Blender", description)
        self.assertIn("references/blender-farm.md", SKILL.read_text())
        self.assertIn("(blender-farm.md)", MACHINE_GUIDE.read_text())
        guide = FARM_GUIDE.read_text()
        before, after = guide.split("nan gpu machines farm start ")
        for term in ("one approval", "packed scene", "external hosts", "medium_storage.runtimes",
                     "blender-4.5-v1", "medium-v1", "256 MiB", "plan_sha256", "max_active_rentals",
                     "47", "1712500", "3425000", "automatic top-ups", "RFC3339", "quote_filters=true",
                     "machine_no_match", "older servers", "local", "same country",
                     "one at a time", "--alternate-host", "alternate_host=true"):
            self.assertIn(term, before)
        for term in ("Ctrl+C", "farm_uncertain", "settled", "complete", "unverified", "24 hours",
                     "FFmpeg", "libx264", "missing frames", "fresh approval", "cost_micros"):
            self.assertIn(term, after)
        actions = [shlex.split(line)[4] for line in guide.splitlines()
                   if line.startswith("nan gpu machines farm ")]
        self.assertEqual(actions, ["plan", "plan", "start", "status", "wait", "assemble", "resume"])


class FarmExamples(CLIHarness):
    def test_lean_plan_offline_matches_the_example_ranges(self):
        if "--lean" not in self.invoke(["nan", "gpu", "machines", "farm", "plan", "--help"]).stdout:
            self.skipTest("local CLI predates lean Blender farms")
        (self.home / "studio.blend").write_bytes(b"BLENDER-v405offline-scene")
        plans = [shlex.split(line) for line in FARM_GUIDE.read_text().splitlines()
                 if line.startswith("nan gpu machines farm plan ")]
        standard, lean = [json.loads(self.invoke(command).stdout) for command in plans]
        self.assertEqual(lean["runtime"], "blender-farm-4.5-v1")
        self.assertEqual(lean["storage"], "medium-v1")
        self.assertEqual(lean["plan"]["runtime"], lean["runtime"])
        self.assertNotEqual(standard["plan_sha256"], lean["plan_sha256"])
        for field in ("frames", "minutes", "width", "height", "samples"):
            self.assertEqual([p["range"][field] for p in standard["plan"]["parts"]],
                             [p["range"][field] for p in lean["plan"]["parts"]])
        self.assertEqual(self.server.calls, [])

    def test_plan_and_reject_wrong_digest_without_network(self):
        if "farm" not in self.invoke(["nan", "gpu", "machines", "--help"]).stdout.split():
            self.skipTest("local CLI predates Blender farms")
        commands = [shlex.split(line) for line in FARM_GUIDE.read_text().splitlines()
                    if line.startswith("nan gpu machines farm ")]
        (self.home / "studio.blend").write_bytes(b"BLENDER-v405offline-scene")
        result = self.invoke(commands[0])
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertEqual((plan["runtime"], plan["storage"]), ("blender-4.5-v1", "medium-v1"))
        self.assertEqual([x["range"]["frames"] for x in plan["plan"]["parts"]],
                         [list(range(1, 73)), list(range(73, 145))])
        start = next(cmd for cmd in commands if cmd[4] == "start")
        args = dict(zip(start[6::2], start[7::2]))
        self.assertEqual(args["--approve"], "PLAN_SHA256")
        self.assertEqual(args["--account"], "EMAIL")
        self.assertEqual((args["--gpu"], args["--region"]), ("RTX 3090", "North America"))
        hold = (int(args["--max-hourly-micros"]) * (90 + 47) + 59) // 60
        self.assertEqual(int(args["--budget-micros"]), 2 * hold)
        self.assertEqual(start[-3:], ["--accept-external", "--alternate-host", "--json"])
        replace = {"PLAN_SHA256": "0" * 64, "EMAIL": "owner@example.org",
                   "RFC3339_TIME": "2099-01-01T10:00:00Z"}
        refusal = self.invoke([replace.get(x, x) for x in start])
        self.assertNotEqual(refusal.returncode, 0)
        self.assertIn("invalid_arguments", refusal.stderr)
        self.assertEqual(self.server.calls, [])


class SessionGuide(unittest.TestCase):
    def test_one_work_plan_has_boundaries_before_upload(self):
        machines = MACHINE_GUIDE.read_text()
        plan = machines.split("nan gpu machines upload ", 1)[0].partition("## Approve one work plan")[2].split("\n## ", 1)[0]
        for term in ("one approval", "preparation", "external host", "reviewed archive", "scripts",
                     "monitor", "pause", "download", "verify", "GPU", "region", "runtime", "duration",
                     "hourly", "maximum", "new spending", "scope", "deletion", "editor", "discard",
                     "both hosts", "Do not ask again"):
            self.assertIn(term, plan)
        for guide in (SKILL.read_text(), SESSION_GUIDE.read_text()):
            self.assertIn("machines.md#approve-one-work-plan", guide)
        for doc in (SKILL.read_text(), (SKILL.parents[2] / "README.md").read_text(),
                    SESSION_GUIDE.read_text(), machines):
            self.assertIn("0.2.57", doc)
            self.assertNotIn("separately from approving a rental", doc)
            self.assertNotIn("Obtain separate permission to share the exact reviewed archive", doc)
        sessions = SESSION_GUIDE.read_text()
        self.assertIn("fresh spending approval", sessions.split("--resume SESSION_ID")[1])
        self.assertIn("discard unsaved changes", sessions)

    def test_quote_filters_survive_resume_and_do_not_relax_approved_terms(self):
        for doc, prefix in ((MACHINE_GUIDE, "nan gpu machines "), (SESSION_GUIDE, "nan gpu machines sessions ")):
            before = doc.read_text().split(prefix + "quote ", 1)[0]
            for term in ("CLI 0.2.59+", "quote_filters=true", '--gpu "RTX 4090"', '--region "North America"',
                         "individually or together", "--resume", "machine_no_match", "Never drop"):
                self.assertIn(term, before)
            self.assertIn("same country", doc.read_text().split(prefix + "start QUOTE_ID ")[0])
        for term in ("RTX 3090", "Africa", "Asia", "Europe", "Latam", "Oceania"):
            self.assertIn(term, MACHINE_GUIDE.read_text().split("nan gpu machines quote ", 1)[0])

    def test_opt_in_changes_just_one_host_before_purchase(self):
        for doc, prefix in ((MACHINE_GUIDE, "nan gpu machines "), (SESSION_GUIDE, "nan gpu machines sessions ")):
            guide = doc.read_text()
            before, after = guide.split(prefix + "start QUOTE_ID ")
            for term in ("--alternate-host", "alternate_host=true", "before purchase", "one immediate",
                         "GPU model", "region", "runtime", "duration", "VRAM", "storage", "price"):
                self.assertIn(term, before)
            self.assertIn("start_outcome_unknown", after)
            self.assertIn("host choice", after)
            self.assertRegex(after, r"start_options_conflict.*stop.*list")
            self.assertIn("alternate_host_unavailable", before)
            self.assertNotIn("--alternate-host", after.splitlines()[0])

    def test_expiry_only_before_a_confirmed_purchase_attempt(self):
        for doc, prefix in ((MACHINE_GUIDE, "nan gpu machines "), (SESSION_GUIDE, "nan gpu machines sessions ")):
            before = doc.read_text().split(prefix + "start QUOTE_ID ")[0]
            policy = before.partition("**If approval takes longer than the quote.**")[2].split("\n\n")[0]
            for term in ("2 minutes", "expires_at", "no start was sent", "quote_expired",
                         "one fresh quote", "without asking again", "GPU model", "region",
                         "storage", "runtime", "duration", "SHA-256", "hourly_micros",
                         "max_micros", "start_outcome_unknown", "start_options_conflict",
                         "no match", "stop", "Never"):
                self.assertIn(term, policy)
            self.assertNotIn("covering this quote", before)
        self.assertIn("same session ID on resume", SESSION_GUIDE.read_text())

    def test_idle_deadline_and_completion_choice(self):
        guide = SESSION_GUIDE.read_text()
        before, after = guide.split("nan gpu machines sessions start QUOTE_ID ")
        for term in ("sessions.quick_idle_seconds=600", "10 minutes", "15 minutes", "resume"):
            self.assertIn(term, before)
        self.assertIn("quick_idle_unavailable", before)
        self.assertIn("idle_seconds", after)
        completion = after.split("nan gpu machines sessions result ")[1].split("nan gpu machines sessions pause ")[0]
        for term in ("continue", "pause", "billable", "10 minutes", "keepalive"):
            self.assertIn(term, completion)

    def test_reclaim_only_the_confirmed_session_snapshot(self):
        guide = SESSION_GUIDE.read_text()
        self.assertNotIn("Only resume uses the session ID", guide)
        listing = "nan gpu machines sessions snapshots --json"
        removal = "nan gpu machines sessions delete-snapshot SESSION_ID --confirm VERSION --json"
        self.assertEqual(guide.count(listing), 1)
        self.assertEqual(guide.count(removal), 1)
        before, after = guide.split(removal)
        for term in (listing, "CLI 0.2.56+", "volume delete", "removable=true", "irreversible",
                     "active session access", "exact session and version"):
            self.assertIn(term, before)
        for term in ("snapshot_changed", "snapshot_delete_outcome_unknown", "fresh approval",
                     "immediately", "expired=true"):
            self.assertIn(term, after)

    def test_select_sessions_before_admitting_new_work(self):
        self.assertIn("references/machine-sessions.md", SKILL.read_text())
        self.assertIn("(machine-sessions.md)", (SKILL.parent / "references/machines.md").read_text())
        guide = SESSION_GUIDE.read_text()
        self.assertNotRegex(guide, r"(?i)\b(codex|claude|hermes|pi|omp|pilot|allowlisted)\b")
        before_quote = guide.split("nan gpu machines sessions quote ", 1)[0]
        for term in ("CLI 0.2.55+", "nan gpu machines capabilities --json", "sessions.available",
                     "sessions.runtimes", "blender-4.5-v1", "128 MiB", "4,096", "/tmp/project",
                     "Idle time", "15 minutes", "850 seconds", "external host", "offline"):
            self.assertIn(term, before_quote)
        for term in ("start_outcome_unknown", "session_action_unknown", "session_not_settled",
                     "command_id_conflict", "snapshot_failed", "storage_full", "transfer_failed",
                     "correction_needed", "--wait-for-space", "billing_ended_at", "remaining_micros",
                     "100 GiB", "30 days", "checkpoint_sha256", "untrusted", "24 hours"):
            self.assertIn(term, guide)
        for block in guide.split("```bash\n")[1:]:
            example = block.split("```", 1)[0].strip().splitlines()
            for line in example:
                if line.startswith("nan gpu machines sessions "):
                    command = shlex.split(line)
                    self.assertIn("--json", command)
                    if command[4] in {"start", "exec", "cancel", "pause", "stop", "delete-snapshot"}:
                        self.assertEqual(len(example), 2)
                        self.assertTrue(example[0].startswith("# Only after"))


class SessionExamples(CLIHarness):
    def quick_cli(self):
        version = subprocess.check_output([self.binary, "--version"], env=self.environment(),
                                          cwd=self.home, text=True, timeout=5).split()[1]
        return tuple(map(int, version.split("-")[0].split("."))) >= (0, 2, 57)

    def test_alternate_host_is_a_single_explicit_opt_in(self):
        root = "/api/gpu/machines"
        session = "06355b4b-7f6d-46c5-bce1-69c3d72759f2"
        rental = "444e8858-5869-47ea-87ae-cb7c602cb4db"
        args = {"QUOTE_ID": ID, "APPROVED_MICROS": "1070000", "RENTAL_MAX": "1070000",
                "SESSION_LIMIT": "3000000"}
        for doc, path, prefix in ((MACHINE_GUIDE, root, "nan gpu machines "),
                                  (SESSION_GUIDE, root + "/sessions", "nan gpu machines sessions ")):
            with self.subTest(path=path):
                guide = doc.read_text()
                line, = [line for line in guide.splitlines() if line.startswith(prefix + "start ")]
                self.assertIn("append `--alternate-host`", guide)
                cmd = [args.get(arg, arg) for arg in shlex.split(line)] + ["--alternate-host"]
                payload = {"quote_id": ID, "max_micros": 1070000, "alternate_host": True}
                if doc == SESSION_GUIDE:
                    payload.update(limit_micros=3000000, idle_seconds=600)
                    reply = dict(session_id=session, rental_id=rental, quote_id=ID, max_micros=1070000,
                                 limit_micros=3000000, idle_seconds=600)
                else:
                    reply = dict(id=rental, project_id=session, quote_id=ID, sha256="a" * 64, minutes=60,
                                 gpu="RTX 4090", region="Europe", status="ready", phase="running",
                                 cost_micros=100, max_micros=1070000, failure_code="")
                caps = machine_caps()
                self.server.route = lambda url, _: caps if url == root + "/capabilities" else reply
                self.server.calls.clear()
                result = self.invoke(cmd)
                if not self.quick_cli():
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(self.server.calls, [])
                    continue
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual([(url, json.loads(body or "null")) for url, body in self.server.calls],
                                 [(root + "/capabilities", None), (path + "/start", payload)])
                del caps["alternate_host"]
                self.server.calls.clear()
                self.assertNotEqual(self.invoke(cmd).returncode, 0)
                self.assertEqual(self.server.calls, [(root + "/capabilities", b"")])
                if doc == SESSION_GUIDE:
                    del caps["sessions"]["quick_idle_seconds"]
                    self.server.calls.clear()
                    self.assertNotEqual(self.invoke(cmd[:-1]).returncode, 0)
                    self.assertEqual(self.server.calls, [(root + "/capabilities", b"")])

    def test_delegate_pause_download_and_quote_resume(self):
        if "sessions" not in self.invoke(["nan", "gpu", "machines", "--help"]).stdout.split():
            self.skipTest("local CLI predates reusable sessions")
        session = "06355b4b-7f6d-46c5-bce1-69c3d72759f2"
        rental = "444e8858-5869-47ea-87ae-cb7c602cb4db"
        command = "8f0c0697-87d1-4380-b9dd-e6b2896a6bc5"
        project = "8686628e-8411-41c9-b263-11107832c500"
        root = "/api/gpu/machines"
        base = root + "/sessions"
        current = base + "/" + rental
        args = {"SESSION_ID": session, "RENTAL_ID": rental, "PROJECT_ID": project,
                "COMMAND_UUID": command, "QUOTE_ID": ID, "RENTAL_MAX": "1070000", "SESSION_LIMIT": "3000000"}
        examples = [[args.get(token, token) for token in shlex.split(line)]
                    for line in SESSION_GUIDE.read_text().splitlines() if line.startswith("nan gpu machines ")]

        def run(action, path, reply, payload=None, flag=None, parts=None):
            cmd, = [c for c in examples if c[3:3+len(action.split())] == action.split()
                    and (flag is None or flag in c)]
            examples.remove(cmd)
            self.server.calls.clear()
            preflight = action == "sessions start" and quick
            responses = {root + "/capabilities": caps, path: reply, **(parts or {})}
            self.server.route = lambda url, _: responses.get(url, {})
            result = self.invoke(cmd)
            self.assertEqual(result.returncode, 0, (cmd, result.stderr))
            if preflight:
                self.assertEqual(self.server.calls.pop(0), (root + "/capabilities", b""))
            self.assertEqual([url for url, _ in self.server.calls], [path, *(parts or {})])
            self.assertEqual(json.loads(self.server.calls[0][1] or "null"), payload)
            return json.loads(result.stdout)

        caps = machine_caps()
        quick = self.quick_cli()
        seen = run("capabilities", root + "/capabilities", caps)
        self.assertTrue(seen["sessions"]["available"])
        if quick:
            self.assertEqual(seen["sessions"]["quick_idle_seconds"], 600)
            self.assertTrue(seen["alternate_host"])
        terms = {"runtime": "pytorch-v1", "minutes": 60}
        quote = dict(terms, session_id=session, quote_id=ID, sha256="a" * 64, collection_seconds=840,
                     gpu="RTX 4090", region="Europe", hourly_micros=600000, max_micros=1070000,
                     expires_at="2099-01-01T10:00:00Z")
        run("sessions quote", base + "/quote", quote, dict(terms, project_id=project), "--project")
        approval = {"quote_id": ID, "max_micros": 1070000, "limit_micros": 3000000}
        if quick:
            approval["idle_seconds"] = 600
        started = dict(approval, session_id=session, rental_id=rental)
        accepted = run("sessions start", base + "/start", started, approval)
        if quick:
            self.assertEqual(accepted["idle_seconds"], 600)
        view = dict(started, runtime="pytorch-v1", gpu="RTX 4090", region="Europe", state="ready",
                    phase="idle", pause_pending=False, created_at="2099-01-01T10:00:00Z",
                    hourly_micros=600000, held_micros=1070000, cost_micros=100000,
                    remaining_micros=1930000, snapshot_bytes=0, resumable=False)
        listed = run("sessions list", base, {"rentals": [view]})
        observed = run("sessions get", current, view)
        if quick:
            self.assertEqual(listed["rentals"][0]["idle_seconds"], 600)
            self.assertEqual(observed["idle_seconds"], 600)
        run("sessions wait", current, view, flag="idle")
        script = self.home / "step.sh"
        script.write_text("cd /tmp/project && python3 main.py\n")
        script.chmod(0o600)
        run("sessions exec", current + "/exec", {"ok": True, "id": command},
            {"command": script.read_text(), "id": command})
        receipt = {"id": command, "rental_id": rental, "state": "succeeded", "exit_code": 0,
                   "skipped": False, "truncated": False, "log_expired": False, "log_base64": "YWJj"}
        result = run("sessions result", current + "/commands/" + command, receipt)
        self.assertNotIn("log_base64", result)
        self.assertEqual((self.home / "step.log").read_bytes(), b"abc")
        run("sessions pause", current + "/pause", {"ok": True}, {})

        header = struct.pack(">8sBHcBHI", b"NANSNAP1", 7, 1, b"f", 6, 8, 3) + b"data.binabc"
        blob = header + hashlib.sha256(header).digest()
        sha = hashlib.sha256(blob).hexdigest()
        saved = dict(view, phase="paused", state="stopped", held_micros=0, remaining_micros=2900000,
                     snapshot_bytes=len(blob), snapshot_expires_at="2099-01-31T10:15:00Z",
                     resumable=True, billing_ended_at="2099-01-01T10:15:00Z")
        run("sessions wait", current, saved, flag="--wait-for-space")
        run("sessions wait", current, saved, flag="settled")
        manifest = {"format": "NANSNAP1", "part_bytes": 8 << 20, "bytes": len(blob),
                    "sha256": sha, "expires_at": saved["snapshot_expires_at"]}
        run("sessions download", current + "/snapshot", manifest,
            parts={current + "/snapshot/" + sha + "/parts/0": blob})
        self.assertEqual((self.home / "recovered/data.bin").read_bytes(), b"abc")
        run("sessions quote", base + "/quote", dict(quote, checkpoint_sha256=sha),
            dict(terms, resume_id=session), "--resume")
        # Independent examples of explicitly authorized interruptions.
        run("sessions cancel", current + "/cancel", {"ok": True}, {"id": command})
        run("sessions stop", current + "/stop", {"ok": True}, {"discard_unsaved": True})

        # Recovery is supported on CLI 0.2.55 even though early removal arrived later.
        if "delete-snapshot" not in self.invoke(["nan", "gpu", "machines", "sessions", "--help"]).stdout.split():
            self.assertEqual([cmd[4] for cmd in examples], ["snapshots", "delete-snapshot"])
            return
        path = root + "/session-snapshots"
        ref = {"session_id": session, "version": "ab" * 32, "bytes": len(blob)}
        entry = dict(ref, expires_at=saved["snapshot_expires_at"], removable=True)
        listed = run("sessions snapshots", path, {"snapshots": [entry]})
        selected, = listed["snapshots"]
        self.assertEqual(selected, entry)
        delete, = examples
        self.assertEqual(delete[-4:], [session, "--confirm", "VERSION", "--json"])
        delete[-2] = selected["version"]
        receipt = dict(ref, expired=True)
        result = run("sessions delete-snapshot", f"{path}/{session}/{ref['version']}", receipt)
        self.assertEqual(result, receipt)
        self.assertEqual(examples, [])


class MachineGuide(unittest.TestCase):
    def test_billable_startup_when_reconnecting(self):
        guide = (SKILL.parent / "references/machines.md").read_text()
        reconnect = guide.split("nan gpu machines wait MACHINE_ID --timeout 9h --json", 1)[1]
        before_stop = reconnect.split("nan gpu machines stop ", 1)[0]
        for term in ("optional", "`billing_started_at`", "`ready_at`", "`billing_ended_at`",
                     "CLI 0.2.53+", "ready_at - billing_started_at", "cost_micros"):
            self.assertIn(term, before_stop)
        self.assertRegex(before_stop, r"`ready_at`.*VM.*receive.*render")
        self.assertRegex(before_stop, r"fail.*charge.*`ready_at`")
        self.assertRegex(before_stop, r"missing.*unknown")

    def test_unreal_approval_and_recovery(self):
        skill = SKILL.read_text()
        _, metadata, body = skill.split("---", 2)
        self.assertIn("Unreal", metadata)
        self.assertIn("Unreal", body.partition("references/machines.md")[0])
        guide = (SKILL.parent / "references/machines.md").read_text()
        before_upload = guide.split("nan gpu machines upload ", 1)[0]
        for term in ("0.2.46", "Movie Render Queue", "--execute", "HighResShot", "--no-ray-tracing", "-DumpMovie",
                     "medium_storage.runtimes", "large_storage.runtimes", "unreal-linux-v1",
                     "3.5 GiB", "256 MiB", "16 GiB", "-NaNStartFrame", "-NaNOutputDir", "%08d.png"):
            self.assertIn(term, before_upload)
        commands = [c for c in machine_examples() if c[3] == "unreal"]
        self.assertCountEqual([c[4] for c in commands], [
            "editor", "editor", "editor-cache", "editor-pack", "editor-pack", "pack", "pack", "pack", "verify"])
        self.assertTrue(all("--execute" not in c for c in commands))
        self.assertIn("nan gpu machines unreal verify capture.zip --plan PLAN_SHA256 --json", guide)
        self.assertIn("result.json", guide)
        self.assertIn("frame.png", guide)
        self.assertLess(guide.index("nan gpu machines unreal verify"), guide.index("--resume MACHINE_ID"))

    def test_private_editor_discovery_and_consent(self):
        skill = SKILL.read_text()
        self.assertIn("remote", skill.split("---")[1])
        guide = (SKILL.parent / "references/machines.md").read_text()
        for doc in (guide, skill, (SKILL.parents[2] / "README.md").read_text()):
            self.assertIn("0.2.50", doc)
        self.assertNotIn("A Machine needs an already packaged", guide)
        before_upload = guide.split("nan gpu machines upload ", 1)[0]
        for term in ("unreal_editor", "unreal-editor-linux-v1", "licensed", "Linux x86-64",
                     "MovieRenderPipeline", "Saved/Renders", "external host", "deletion",
                     "--ddc SignalLab/DerivedDataCache/DDC.ddp", "4,096", "64 KiB"):
            self.assertIn(term, before_upload)
        for term in ("--distinct", "captured: false", "editor_sha256", "PLAN_SHA256", "engine.log"):
            self.assertIn(term, guide)

    def test_duplicate_pngs_abort_mrq_before_optional_verification(self):
        guide = (SKILL.parent / "references/machines.md").read_text()
        before_quote = guide.split("nan gpu machines quote ", 1)[0]
        self.assertRegex(before_quote, r"byte-identical PNGs.*same shot.*batch.*without `--distinct`")

    def test_volume_access_and_transfer_warnings(self):
        guide = (SKILL.parent / "references/machines.md").read_text()
        volumes = guide.partition("## Keep files between rentals")[2].split("\n## ", 1)[0]
        before_push = volumes.split("nan gpu machines volume push ", 1)[0]
        for doc in (before_push, SKILL.read_text(), (SKILL.parents[2] / "README.md").read_text()):
            self.assertIn("0.2.52+", doc)
        for term in ("active subscription", "permissions", "`list`", "`get`", "`pull`", "up to 30 days",
                     "own copy", "before losing", "`push`", "`stage`", "recognizable secrets", "can miss"):
            self.assertIn(term, before_push)
        self.assertNotIn("does not scan the contents", volumes)
        self.assertRegex(volumes.split("nan gpu machines volume pull ", 1)[0], r"Windows.*private.*permissions")

    def test_editor_rental_windows(self):
        guide = (SKILL.parent / "references/machines.md").read_text()
        self.assertIn("241 minutes for 4 GiB without a checkpoint", guide)
        self.assertIn("258 minutes with an additional 1 GiB checkpoint", guide)

    def test_volume_snapshot_limits_and_approval(self):
        skill = SKILL.read_text()
        self.assertIn("volume snapshots", skill.split("---")[1])
        self.assertIn("volume snapshots", skill.split("---")[2].partition("references/machines.md")[0])
        guide = (SKILL.parent / "references/machines.md").read_text()
        volumes = guide.partition("## Keep files between rentals")[2].split("\n## ", 1)[0]
        for term in ("volume_storage", "100 GiB", "64 GiB", "128 versions", "eight unfinished",
                     "30 days", "24 hours of inactivity", "8 MiB", "512 MiB", "4 GiB",
                     "medium-v1", "large-v1", "original reviewed pack", "complete: true",
                     "destination project", "external host", "without downloading", "does not mount"):
            self.assertIn(term, volumes)
        self.assertLess(volumes.index("volume_storage"), volumes.index("volume push"))
        commands = [c[4:] for c in machine_examples() if c[3] == "volume"]
        self.assertCountEqual([c[0] for c in commands], ["push", "list", "get", "pull", "stage", "delete"])
        for c in commands:
            if c[0] in ("push", "stage"):
                self.assertIn("--accept-external", c)
                self.assertEqual(c[c.index("--sha256") + 1], "REVIEWED_SHA256")
            if c[0] == "delete":
                self.assertEqual(c, ["delete", "SNAPSHOT_ID", "--confirm", "SNAPSHOT_ID", "--json"])
        self.assertIn("--resume SNAPSHOT_ID", volumes)
        self.assertIn("--resume PROJECT_ID", volumes)

    def test_blender_discovery_and_preflight(self):
        skill = SKILL.read_text()
        _, metadata, body = skill.split("---", 2)
        self.assertIn("Blender", metadata)
        self.assertIn("Blender", body.partition("references/machines.md")[0])
        guide = (SKILL.parent / "references/machines.md").read_text()
        before_upload = guide.split("nan gpu machines upload ", 1)[0]
        for token in ("0.2.38", "runtimes", "blender-4.5-v1", "/opt/blender/blender",
                      "--disable-autoexec", "--python-exit-code 1", "CUDA", "/tmp/output.bin"):
            self.assertIn(token, before_upload)

    def test_route_and_approval_boundaries(self):
        skill = SKILL.read_text()
        self.assertIn("GPU Machines", skill.split("---")[1])
        self.assertIn("references/machines.md", skill)
        readme = (SKILL.parents[2] / "README.md").read_text()
        self.assertIn("references/machines.md", readme)
        ref = (SKILL.parent / "references/machines.md").read_text()
        for doc in (readme, skill, ref):
            self.assertNotRegex(doc, r"(?i)\b(pilot|enabled accounts|allowlisted)\b")
        for term in ("nan gpu machines capabilities --json", "available: true", "pytorch-v1", "start_outcome_unknown",
                     "checkpoint_limited", "billing_ended_at", "/tmp/output.bin",
                     "/tmp/checkpoint.bin", "/tmp/resume.bin", "checkpoint_sha256"):
            self.assertIn(term, ref)
        for block in ref.split("```bash\n")[1:]:
            example = block.split("```", 1)[0].strip().splitlines()
            for line in example:
                if line.startswith(("nan gpu machines upload ", "nan gpu machines start ",
                                    "nan gpu machines stop ", "nan gpu machines volume push ",
                                    "nan gpu machines volume stage ", "nan gpu machines volume delete ")):
                    self.assertEqual(len(example), 2)
                    self.assertTrue(example[0].startswith("# Only after"))
        self.assertEqual({cmd[3] for cmd in machine_examples()}, {
            "capabilities", "pack", "upload", "quote", "start", "list",
            "get", "wait", "stop", "checkpoint", "output", "unreal", "volume",
            "datasets", "logs",
        })


class MachineExamples(CLIHarness):
    def test_unreal_editor_plans_never_execute_or_connect(self):
        commands = [c for c in machine_examples() if c[3:5] == ["unreal", "editor"]]
        self.assertEqual(len(commands), 2)
        for cmd in commands:
            (self.home / cmd[5]).write_text('{"FileVersion":3}')
            self.assertNotIn("--execute", cmd)
            result = self.invoke(cmd)
            self.assertEqual(result.returncode, 0, result.stderr)
            plan = json.loads(result.stdout)
            self.assertTrue(plan["local_only"])
            self.assertFalse(plan["executed"])
            self.assertFalse(plan["frames_verified"])
            asset = cmd[cmd.index("--queue" if "--queue" in cmd else "--preset") + 1]
            self.assertIn("-MoviePipelineConfig=" + asset, plan["argv"])
        self.assertFalse(self.server.calls)

    def test_private_editor_cache_and_packing_stay_offline(self):
        commands = machine_examples()
        cache, = [c for c in commands if c[3:5] == ["unreal", "editor-cache"]]
        with zipfile.ZipFile(self.home / cache[5], "w") as archive:
            archive.writestr("Engine/Build/Build.version", '{"MajorVersion":5,"MinorVersion":9}')
            archive.writestr("Engine/Binaries/Linux/UnrealEditor",
                             b"\x7fELF\x02\x01" + bytes(12) + b"\x3e\x00")
            archive.writestr("Engine/Binaries/Linux/UnrealEditor.debug", "symbols")
        result = self.invoke(cache)
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertTrue(receipt["local_only"])
        self.assertEqual(receipt["skipped_entries"], 1)
        reduced = self.home / cache[cache.index("--out") + 1]
        self.assertEqual(receipt["sha256"], hashlib.sha256(reduced.read_bytes()).hexdigest())

        guide = (SKILL.parent / "references/machines.md").read_text()
        shots = guide.partition("`--shots shots.json`")[2].split("```json\n", 1)[1].split("```", 1)[0]
        (self.home / "shots.json").write_text(shots)
        project = self.home / "SignalLab"
        (project / "Content").mkdir(parents=True)
        (project / "SignalLab.uproject").write_text(json.dumps({
            "FileVersion": 3, "EngineAssociation": "5.9",
            "Plugins": [{"Name": "MovieRenderPipeline", "Enabled": True}],
        }))
        for asset in ("Hall.umap", "Signal.uasset", "Film.uasset", "Detail.uasset"):
            (project / "Content" / asset).write_bytes(b"fixture")
        ddc = project / "DerivedDataCache/DDC.ddp"
        ddc.parent.mkdir()
        ddc.write_bytes(b"private")
        packs = [c for c in commands if c[3:5] == ["unreal", "editor-pack"]]
        self.assertCountEqual(["--shots" in cmd for cmd in packs], [False, True])
        for cmd in packs:
            batch = "--shots" in cmd
            if batch:
                cmd = cmd + ["--ddc", str(ddc.relative_to(self.home))]
            result = self.invoke(cmd)
            self.assertEqual(result.returncode, 0, result.stderr)
            manifest = json.loads(result.stdout)
            self.assertTrue(manifest["local_only"])
            tar = self.home / cmd[cmd.index("--out") + 1]
            self.assertEqual(manifest["sha256"], hashlib.sha256(tar.read_bytes()).hexdigest())
            self.assertEqual("DerivedDataCache/DDC.ddp" in manifest["files"], batch)
            with tarfile.open(tar) as bundle:
                plan = bundle.extractfile("render.json").read()
            self.assertEqual(manifest["plan"], hashlib.sha256(plan).hexdigest())
            settings = json.loads(plan)
            self.assertEqual(settings["storage"], "large-v1")
            self.assertEqual(settings["total"], 84 if batch else 60)
            self.assertEqual(settings["timeout_seconds"], 5400 if batch else 2700)
            if batch:
                self.assertEqual([x["frames"] for x in settings["shots"]], [60, 24])
            tar.unlink()
        self.assertFalse(self.server.calls)

    def test_private_editor_quote_checks_engine_before_post(self):
        runtime = "unreal-editor-linux-v1"
        cmd, = [c for c in machine_examples() if c[3] == "quote" and runtime in c]
        editor = "b" * 64
        argv = [{"PROJECT_ID": ID, "EDITOR_ZIP_SHA256": editor}.get(arg, arg) for arg in cmd]
        expected = {"project_id": ID, "storage": "large-v1", "runtime": runtime,
                    "minutes": 300, "editor_sha256": editor}
        caps = {"version": 1, "available": True, "runtime": "pytorch-v1",
                "min_minutes": 15, "max_minutes": 480, "part_bytes": 8 << 20,
                "project_bytes": 512 << 20, "output_bytes": 512 << 20,
                "checkpoint_bytes": 128 << 20,
                "large_storage": {"storage": "large-v1", "runtimes": ["unreal-linux-v1"],
                                  "project_bytes": 4 << 30, "output_bytes": 4 << 30,
                                  "checkpoint_bytes": 1 << 30, "scratch_bytes": 16 << 30,
                                  "checkpoint_total_bytes": 16 << 30, "collection_seconds": 6516}}
        quote = {"quote_id": ID, "runtime": runtime, "storage": "large-v1", "editor_sha256": editor,
                 "sha256": "a" * 64, "minutes": 300, "collection_seconds": 6516,
                 "gpu": "RTX 4090", "region": "Europe", "hourly_micros": 600000,
                 "max_micros": 3470000, "expires_at": "2099-01-01T00:00:00Z"}
        self.server.route = lambda path, _: caps if path.endswith("/capabilities") else quote
        for digest in (None, "c" * 64, editor):
            if digest:
                caps["unreal_editor"] = {"runtime": runtime, "storage": "large-v1",
                                         "bytes": 1000000, "sha256": digest}
            result = self.invoke(argv)
            if digest != editor:
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual([path for path, _ in self.server.calls], ["/api/gpu/machines/capabilities"])
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), quote)
                self.assertEqual([path for path, _ in self.server.calls],
                                 ["/api/gpu/machines/capabilities", "/api/gpu/machines/quote"])
                self.assertEqual(json.loads(self.server.calls[-1][1]), expected)
            self.server.calls.clear()
        quote["editor_sha256"] = "d" * 64
        self.assertNotEqual(self.invoke(argv).returncode, 0)
        self.assertEqual([path for path, _ in self.server.calls],
                         ["/api/gpu/machines/capabilities", "/api/gpu/machines/quote"])

    def test_unreal_pack_is_offline_and_pins_the_plan(self):
        with zipfile.ZipFile(self.home / "BUILD.zip", "w") as build:
            # Just an ELF identification header. Packing must never execute it.
            build.writestr("Linux/Hall/Binaries/Linux/Hall",
                           b"\x7fELF\x02\x01" + bytes(12) + b"\x3e\x00")
            build.writestr("Linux/Hall/Content/scene.pak", b"scene")
        commands = [c for c in machine_examples() if c[3:5] == ["unreal", "pack"]]
        self.assertEqual(len(commands), 3)
        for cmd in commands:
            result = self.invoke(cmd)
            self.assertEqual(result.returncode, 0, result.stderr)
            manifest = json.loads(result.stdout)
            self.assertTrue(manifest["local_only"])
            archive = self.home / cmd[cmd.index("--out") + 1]
            self.assertEqual(manifest["sha256"], hashlib.sha256(archive.read_bytes()).hexdigest())
            with tarfile.open(archive) as project:
                config = project.extractfile("render.json").read()
            self.assertEqual(manifest["plan"], hashlib.sha256(config).hexdigest())
            settings = json.loads(config)
            self.assertEqual(settings["storage"], "medium-v1")
            mode = cmd[cmd.index("--mode") + 1] if "--mode" in cmd else "still"
            self.assertEqual(settings["mode"], mode)
            self.assertEqual(settings["total"], {"still": 1, "movie": 72, "sequence": 120}[mode])
            if mode == "sequence":
                self.assertEqual(settings["batch"], 24)
            elif mode == "movie":
                self.assertNotIn("--batch-frames", cmd)
            archive.unlink()
        self.assertFalse(self.server.calls)

    def test_unreal_verification_rejects_diagnostics_offline(self):
        verify, = [c for c in machine_examples() if c[3:5] == ["unreal", "verify"]]
        with zipfile.ZipFile(self.home / "capture.zip", "w") as capture:
            capture.writestr("result.json", '{"captured":false}')
            capture.writestr("engine.log", "private log")
        result = self.invoke([item.replace("PLAN_SHA256", "a" * 64) for item in verify])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout or result.stderr)["error"], "capture_failed")
        self.assertNotIn("private log", result.stdout + result.stderr)
        self.assertFalse(self.server.calls)

    def test_unreal_quotes_keep_storage_and_runtime(self):
        commands = [c for c in machine_examples() if c[3] == "quote" and "unreal-linux-v1" in c]
        self.assertCountEqual(["--resume" in c for c in commands], [False, True])
        previous = "f1ecd63f-cc4d-40c5-b354-74603b784dfc"
        caps = {"version": 1, "available": True, "runtime": "pytorch-v1",
                "min_minutes": 15, "max_minutes": 480, "part_bytes": 8 << 20,
                "project_bytes": 512 << 20, "output_bytes": 512 << 20,
                "checkpoint_bytes": 128 << 20,
                "medium_storage": {"storage": "medium-v1", "runtimes": ["unreal-linux-v1"],
                                   "project_bytes": 4 << 30, "output_bytes": 1 << 30,
                                   "checkpoint_bytes": 256 << 20, "scratch_bytes": 16 << 30,
                                   "checkpoint_total_bytes": 4 << 30, "collection_seconds": 1908}}
        for cmd in commands:
            minutes = int(cmd[cmd.index("--minutes") + 1])
            expected = {"project_id": ID, "minutes": minutes, "runtime": "unreal-linux-v1",
                        "storage": "medium-v1"}
            quote = {"quote_id": ID, "runtime": "unreal-linux-v1", "storage": "medium-v1",
                     "sha256": "a" * 64, "minutes": minutes, "collection_seconds": 1908,
                     "gpu": "RTX 3090", "region": "Europe", "hourly_micros": 600000,
                     "max_micros": (minutes + 47) * 10000, "expires_at": "2099-01-01T00:00:00Z"}
            if "--resume" in cmd:
                expected["resume_id"] = previous
                quote["checkpoint_sha256"] = "b" * 64
            self.server.route = lambda path, _: caps if path.endswith("/capabilities") else quote
            result = self.invoke([{"PROJECT_ID": ID, "MACHINE_ID": previous}.get(x, x) for x in cmd])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), quote)
            self.assertEqual([path.split("/")[-1] for path, _ in self.server.calls], ["capabilities", "quote"])
            self.assertEqual(json.loads(self.server.calls[-1][1]), expected)
            self.server.calls.clear()

    def test_blender_quotes_pin_runtime_and_checkpoint(self):
        runtime = "blender-4.5-v1"
        previous = "f1ecd63f-cc4d-40c5-b354-74603b784dfc"
        args = {"PROJECT_ID": ID, "MACHINE_ID": previous}
        commands = [c for c in machine_examples() if c[3] == "quote" and runtime in c]
        self.assertCountEqual(["--resume" in c for c in commands], [False, True])
        for cmd in commands:
            argv = [args.get(arg, arg) for arg in cmd]
            minutes = int(argv[argv.index("--minutes") + 1])
            expected = {"project_id": ID, "minutes": minutes, "runtime": runtime}
            quote = {"quote_id": ID, "runtime": runtime, "sha256": "a" * 64,
                     "minutes": minutes, "collection_seconds": 780, "gpu": "RTX 3090",
                     "region": "Europe", "hourly_micros": 600000,
                     "max_micros": (minutes + 47) * 10000, "expires_at": "2099-01-01T00:00:00Z"}
            if "--resume" in argv:
                expected["resume_id"] = previous
                quote["checkpoint_sha256"] = "b" * 64
            self.server.response = quote
            result = self.invoke(argv)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), quote)
            self.server.response = dict(quote, runtime="pytorch-v1")
            self.assertNotEqual(self.invoke(argv).returncode, 0)
            self.assertEqual([json.loads(data) for _, data in self.server.calls], [expected, expected])
            self.assertTrue(all(path.endswith("/machines/quote") for path, _ in self.server.calls))
            self.server.calls.clear()

    def supports_volumes(self):
        return "volume" in self.invoke(["nan", "gpu", "machines", "--help"]).stdout.split()

    def test_stage_reviewed_archive_without_download_or_rental(self):
        if not self.supports_volumes():
            self.skipTest("local CLI predates volume snapshots")
        project_id = "8c20d5b9-4add-4716-834b-eaab7f39a908"
        root = "/api/gpu/machines"
        snapshot_path = f"{root}/volumes/{ID}"
        project_path = f"{root}/projects/{project_id}"
        sha = "a" * 64
        caps = {"version": 1, "available": True, "runtime": "pytorch-v1", "min_minutes": 15,
                "max_minutes": 480, "part_bytes": 8 << 20, "project_bytes": 512 << 20,
                "output_bytes": 512 << 20, "checkpoint_bytes": 128 << 20,
                "volume_storage": {"snapshot_bytes": 64 << 30, "total_bytes": 100 << 30,
                                   "part_bytes": 8 << 20, "retention_days": 30}}
        project = {"id": project_id, "bytes": 2048, "uploaded_bytes": 0, "sha256": sha, "complete": False}
        snapshot = dict(project, name="Scene", id=ID, uploaded_bytes=2048, complete=True,
                        expires_at="2099-01-01T10:00:00Z")
        final = dict(project, uploaded_bytes=2048, complete=True)
        replies = {root + "/capabilities": caps, snapshot_path: snapshot,
                   root + "/projects": project, project_path: project,
                   snapshot_path + "/projects/" + project_id + "/parts/0": dict(project, uploaded_bytes=2048),
                   project_path + "/finish": final}
        self.server.route = lambda path, _: replies.get(path, {})
        stage, = [c for c in machine_examples() if c[3:5] == ["volume", "stage"]]
        argv = [{"SNAPSHOT_ID": ID, "REVIEWED_SHA256": sha}.get(arg, arg) for arg in stage]
        for resume in ([], ["--resume", project_id]):
            self.server.calls.clear()
            result = self.invoke(argv + resume)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), final)
            self.assertEqual([path for path, _ in self.server.calls], [
                root + "/capabilities", snapshot_path, project_path if resume else root + "/projects",
                snapshot_path + "/projects/" + project_id + "/parts/0", project_path + "/finish"])
            self.assertEqual(self.server.calls[-2][1], b"")
        self.server.calls.clear()
        snapshot["sha256"] = "b" * 64
        self.assertNotEqual(self.invoke(argv).returncode, 0)
        self.assertEqual([path for path, _ in self.server.calls], [root + "/capabilities", snapshot_path])

    def test_guide_commands(self):
        volumes = self.supports_volumes()
        for cmd in machine_examples():
            if cmd[3] == "volume" and not volumes:
                continue
            self.assertIn("--json", cmd)
            with self.subTest(command=cmd[3]):
                help_text = self.invoke((cmd[:5] if cmd[3] in ("unreal", "volume", "datasets") else cmd[:4]) + ["--help"])
                self.assertEqual(help_text.returncode, 0, help_text.stderr)
                for flag in (arg for arg in cmd if arg.startswith("--")):
                    self.assertIn(flag, help_text.stdout)

        project = self.home / "project"
        project.mkdir()
        (project / "main.py").write_text("raise RuntimeError('must not execute')")
        (project / "utils.py").write_text("value = 1")
        pack = next(c for c in machine_examples() if c[3] == "pack")
        result = self.invoke(pack)
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads(result.stdout)
        self.assertTrue(manifest["local_only"])
        self.assertEqual(manifest["files"], ["main.py", "utils.py"])
        archive = (self.home / "project.tar").read_bytes()
        self.assertEqual(manifest["sha256"], hashlib.sha256(archive).hexdigest())
        self.assertEqual(self.server.calls, [])

    def test_approved_launch_and_reconnection(self):
        quote = "b1ea91f6-06c8-4447-a763-7147f9bbb9fb"
        machine = {"id": ID, "project_id": ID, "quote_id": quote,
                   "sha256": "a" * 64, "minutes": 120, "gpu": "RTX 4090",
                   "region": "Europe", "status": "ready", "phase": "running",
                   "cost_micros": 100, "max_micros": 1252500, "failure_code": ""}
        args = {"QUOTE_ID": quote, "APPROVED_MICROS": "1252500", "MACHINE_ID": ID}
        for action in ("start", "list", "get", "wait"):
            cmd = next(c for c in machine_examples() if c[3] == action)
            if action == "wait":
                machine.update(status="stopped", phase="done")
            self.server.response = {"machines": [machine]} if action == "list" else machine
            result = self.invoke([args.get(arg, arg) for arg in cmd])
            self.assertEqual(result.returncode, 0, result.stderr)
            record = json.loads(result.stdout)
            observed = record["machines"][0] if action == "list" else record
            for field in ("quote_id", "id", "status", "phase", "max_micros"):
                self.assertEqual(observed[field], machine[field])
        writes = [json.loads(data) for _, data in self.server.calls if data]
        self.assertEqual(writes, [{"quote_id": quote, "max_micros": 1252500}])


class AdapterWorkflow(CLIHarness):
    def test_comparison_progress(self):
        skill = SKILL.read_text().split("## Compare on one GPU", 1)[1]
        help_text = self.invoke(["nan", "gpu", "compare", "--help"]).stdout
        for flag in ("--progress", "--resume", "--checkpoint", "--diagnostics",
                     "--task-labels", "--batch-size", "--rental-until"):
            self.assertIn(flag, help_text)
            self.assertIn(flag, skill)
        for term in ("0.2.26", "field_metrics", "strict_rate_bp", "pending_pairs", "restored_pairs",
                     "allocation_method", "exclusive_rental_equal_share", "512 KiB",
                     "Never add overlapping batches", "Pauses keep billing",
                     "rental_deadline", "false_attribution", "omissions"):
            self.assertIn(term, skill)

    def test_pinned_chat_tokenizer(self):
        skill = SKILL.read_text()
        for term in ("0.2.25", "tokenizer-compat/tokenizer.json", "tokenizer_path",
                     "tokenizer_revision", "tokenizer_sha256", "tokenizer_bytes",
                     "chatml-empty-think", "<think></think>"):
            self.assertIn(term, skill)
        result = self.invoke(["nan", "gpu", "jobs", "prepare-chat", "--help"])
        self.assertIn("chatml-empty-think", result.stdout)


    def example(self, prefix):
        matches = [shlex.split(part) for part in SKILL.read_text().split(chr(96))
                   if part.startswith("nan gpu " + prefix + " ") and "--json" in part
                   and ("--lora-job" in part or prefix not in ("check", "quote"))]
        self.assertEqual(len(matches), 1, prefix)
        return matches[0]

    def test_commands_use_supported_options(self):
        for prefix in ("jobs prepare-chat", "check", "quote", "compare --paired", "comparison-cost"):
            argv = self.example(prefix)
            help_cmd = ["nan", "gpu", *prefix.split(" --")[0].split(), "--help"]
            help_result = self.invoke(help_cmd)
            self.assertEqual(help_result.returncode, 0)
            for flag in [arg for arg in argv if arg.startswith("--")]:
                self.assertIn(flag, help_result.stdout.split(), prefix)
            if prefix == "jobs prepare-chat":
                self.assertNotIn("--out", argv)
                self.assertIn("--use-hf-token", help_result.stdout)
                self.assertIn("--out", help_result.stdout)
                # Only the length is invalid. The CLI must stop before downloading a tokenizer.
                argv[argv.index("--revision") + 1] = "a" * 40
                for flag, prompt in (("--input", "First"), ("--validation", "Second")):
                    row = {"messages": [{"role": "user", "content": prompt},
                                        {"role": "assistant", "content": "Answer"}]}
                    (self.home / argv[argv.index(flag) + 1]).write_text(json.dumps(row) + "\n")
                argv[argv.index("--sequence-length") + 1] = "31"
                result = self.invoke(argv)
                self.assertNotEqual(result.returncode, 0)
                error = json.loads(result.stderr)
                self.assertEqual(error["error"], "invalid_arguments")
                self.assertIn("sequence length of 32 to 2048", error["message"])
            if prefix == "compare --paired":
                self.assertNotIn("--include-answers", argv)
                self.assertNotIn("--variant", argv)
                self.assertNotIn("--base", argv)
                argv[argv.index("--paired") + 1] = ID
                argv.remove("--send-messages")
                result = self.invoke(argv)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("--send-messages", result.stderr)
        self.assertEqual(self.server.calls, [])

    def test_private_adapter_preview(self):
        for action in ("check", "quote"):
            argv = [ID if arg == "JOB_ID" else arg for arg in self.example(action)]
            self.assertNotIn("--lora", argv)
            model = {"model": "OWNER/MODEL", "inference_engine": "vllm", "restricted": True,
                     "lora": {"model": "_nan--jobs/" + ID, "revision": "a" * 40}}
            if action == "quote":
                model = {"currency": "eur", "quotes": [
                    {**model, "id": ID, "max_cost_micros": 200000, "gpu_count": 1,
                     "engine_config": {"enable_prefix_caching": False}}]}
            self.server.response = model
            result = self.invoke(argv)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), model)
            _, body = self.server.calls[-1]
            self.assertEqual(json.loads(body)["lora"], "job:" + ID)
            if action == "quote":
                self.assertNotIn("engine_config", json.loads(body))
                offer = json.loads(result.stdout)["quotes"][0]
                self.assertEqual(offer["gpu_count"], 1)
                self.assertIs(offer["engine_config"]["enable_prefix_caching"], False)
        self.assertEqual([path for path, _ in self.server.calls],
                         ["/api/gpu/model-info", "/api/gpu/quotes?regions=2"])

    def test_training_quote_pins_preview_revision(self):
        guide = SKILL.read_text()
        example = next(part for part in guide.split(chr(96))
                       if part.startswith("nan gpu jobs quote finetune OWNER/MODEL --revision COMMIT_SHA"))
        sha = "a" * 40
        argv = shlex.split(example.replace("COMMIT_SHA", sha).replace("DATA_ID", ID))
        help_result = self.invoke(["nan", "gpu", "jobs", "quote", "--help"])
        for flag in [arg for arg in argv if arg.startswith("--")]:
            self.assertIn(flag, help_result.stdout.split())
        self.server.response = {"currency": "eur", "quotes": [
            {"id": ID, "job": {"kind": "finetune"}, "model": "OWNER/MODEL",
             "revision": sha, "max_cost_micros": 200000}]}
        result = self.invoke(argv)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.server.calls), 1)
        path, body = self.server.calls[0]
        self.assertEqual(path, "/api/gpu/jobs/quotes?regions=2")
        quote = json.loads(body)
        self.assertEqual(quote["revision"], sha)
        self.assertNotIn("revision", quote["job"])
        self.assertEqual(quote["job"]["sequence_length"], 512)
        self.assertIn("revision_mismatch", guide)

    def test_comparison_settlement_uses_only_ids(self):
        argv = self.example("comparison-cost")
        rental, comparison = ID[:-1] + "1", ID[:-1] + "2"
        evidence = {"rental_id": rental, "engine": "vllm", "base_revision": "a" * 40}
        arm = {"endpoint_id": ID, "valid": 1, "outcomes": {"valid": 1}}
        summary = {"paired": True, "comparison_id": comparison, "schema_version": 1,
                   "cases": 1, "valid_pairs": 1, "status": "complete",
                   "base": {**arm, "selector": "dedicated/" + ID + ":base",
                            "evidence": {**evidence, "variant": "base"}},
                   "variant": {**arm, "selector": "dedicated/" + ID,
                               "evidence": {**evidence, "variant": "adapter", "adapter_revision": "b" * 40}}}
        filename = self.home / "summary.json"
        filename.write_text(json.dumps(summary))
        argv[argv.index("--summary") + 1] = str(filename)
        for status, requests, total, cost, attributable in (
            ("settled", 2, 2, 12345, True),
            ("pending", 2, 2, None, False),
            ("shared", 2, 4, None, False),
            ("settled", 2, 4, 12345, False),
            ("settled", 4, 4, 12345, False),
        ):
            with self.subTest(status=status, requests=requests, total=total):
                self.server.calls.clear()
                self.server.response = {"rental_id": rental, "comparison_id": comparison, "endpoint_id": ID,
                                        "requests": requests, "rental_requests": total, "currency": "EUR",
                                        "status": status, "cost_micros": cost}
                result = self.invoke(argv)
                self.assertEqual(result.returncode, 0, result.stderr)
                receipt = json.loads(result.stdout)
                self.assertEqual(receipt["status"], status)
                self.assertEqual(receipt["cost_micros"], cost)
                for key, numerator, denominator in (
                    ("average_per_valid", 12345, 2),
                    ("average_per_100_valid", 1234500, 2),
                    ("average_per_pair", 12345, 1),
                ):
                    expected = {"numerator_micros": numerator, "denominator": denominator}
                    self.assertEqual(receipt[key], expected if attributable else None)
                self.assertEqual(self.server.calls, [
                    (f"/api/gpu/comparisons/{rental}/cost?comparison_id={comparison}", b"")])


class PlanGuide(CLIHarness):
    def test_preview_help_and_plan_consent(self):
        result = self.invoke(["nan", "gpu", "jobs", "prepare-hf", "--help"])
        self.assertEqual(result.returncode, 0)
        for option in ("--repo-type", "--file", "--revision", "--out", "--use-hf-token"):
            self.assertIn(option, result.stdout)
        for action in ("enable", "cancel"):
            command = next(part for part in SKILL.read_text().split(chr(96))
                           if part.startswith(f"nan gpu jobs plan {action} ROOT_ID "))
            argv = shlex.split(command.replace("ROOT_ID", ID).replace("UNTIL_RFC3339", "2099-12-30T12:00:00Z"))
            argv.remove("--confirm")
            self.assertNotEqual(self.invoke(argv).returncode, 0)
        self.assertEqual(self.server.calls, [])


class EngineGuide(CLIHarness):
    def environment(self):
        blocked = "http://127.0.0.1:1"
        return {**super().environment(), "HTTP_PROXY": blocked, "HTTPS_PROXY": blocked}

    def test_compare_engines_without_credentials_or_network(self):
        (self.home / ".config/nan/session.json").unlink()
        result = self.invoke(["nan", "gpu", "engines", "--json"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.server.calls, [])
        guide = json.loads(result.stdout)
        self.assertEqual(guide["schema_version"], 1)
        self.assertEqual(guide["default"], "auto")
        self.assertIs(guide["remote_code"], False)
        engines = {entry["id"]: entry for entry in guide["engines"]}
        self.assertEqual(engines["auto"]["kind"], "policy")
        self.assertEqual(engines["vllm"]["images"], "conditional")
        self.assertEqual(engines["vllm"]["lora"], "conditional")
        for name in ("llama_cpp", "transformers"):
            with self.subTest(engine=name):
                self.assertEqual(engines[name]["images"], "unsupported")
                self.assertEqual(engines[name]["lora"], "unsupported")
                self.assertEqual(engines[name]["concurrency"], "single")
        self.assertEqual(engines["transformers"]["max_gpus"], 1)
        self.assertEqual(engines["vllm"]["kind"], "runtime")
        self.assertEqual(engines["vllm"]["concurrency"], "configurable")
        self.assertEqual(engines["llama_cpp"]["max_gpus"], 16)
        self.assertEqual(guide["docs"], "https://nan.builders/docs/dedicated-gpu#inference-engines")
        self.assertIn(guide["docs"], SKILL.read_text())


class DockerImage(CLIHarness):
    def setUp(self):
        super().setUp()
        self.image = self.home / "private-image"
        self.manifest = docker_fixture(self.image)

    def environment(self):
        return {**super().environment(), "PATH": os.environ["PATH"]}

    def assert_not_executed(self):
        self.assertFalse((self.home / "executed").exists())
        self.assertFalse((self.image / "executed").exists())

    def test_offline_check_image(self):
        (self.home / ".config/nan/session.json").unlink()
        result = self.invoke(["nan", "gpu", "jobs", "check-image", str(self.image),
                              "--digest", self.manifest, "--json"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "local_only": True,
            "digest": self.manifest,
            "profile": "app-v1",
            "platform": "linux/amd64",
            "hosted_execution": False,
            "capabilities_checked": False,
        })
        self.assertEqual(self.server.calls, [])
        self.assert_not_executed()

    def test_hosted_quote_image(self):
        packet = expected_packet(self.manifest)
        digest_hex = hashlib.sha256(packet).hexdigest()
        response = {
            "quote_id": ID,
            "runtime": "docker",
            "sha256": digest_hex,
            "gpu": "L4",
            "region": "Europe",
            "hourly_micros": 450000,
            "max_micros": 342000,
            "expires_at": "2099-12-01T10:00:00Z",
            "timeout_seconds": 70,
        }

        def route(path, _data):
            if path != "/api/gpu/jobs/isolated/quote":
                raise AssertionError(f"unexpected request {path}")
            return response

        self.server.route = route
        result = self.invoke(["nan", "gpu", "jobs", "isolated", "quote",
                              "--image", str(self.image), "--digest", self.manifest, "--json"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), response)
        self.assertNotIn(str(self.image), result.stdout + result.stderr)
        self.assertEqual(len(self.server.calls), 1)
        path, raw = self.server.calls[0]
        self.assertEqual(path, "/api/gpu/jobs/isolated/quote")
        body = json.loads(raw)
        self.assertEqual(set(body), {"runtime", "bundle_b64", "sha256"})
        self.assertEqual(body["runtime"], "docker")
        self.assertEqual(body["sha256"], digest_hex)
        bundle = base64.b64decode(body["bundle_b64"], validate=True)
        self.assertEqual(base64.b64encode(bundle).decode(), body["bundle_b64"])
        self.assertEqual(bundle, packet)
        self.assert_not_executed()

    def test_mismatched_digest_never_reaches_network(self):
        wrong = "sha256:" + "0" * 64
        self.assertNotEqual(wrong, self.manifest)
        for argv in (
            ["nan", "gpu", "jobs", "check-image", str(self.image), "--digest", wrong, "--json"],
            ["nan", "gpu", "jobs", "isolated", "quote", "--image", str(self.image),
             "--digest", wrong, "--json"],
        ):
            with self.subTest(argv=argv):
                result = self.invoke(argv)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertEqual(json.loads(result.stderr)["error"], "invalid_image")
                self.assertNotIn(str(self.image), result.stderr)
        self.assertEqual(self.server.calls, [])
        self.assert_not_executed()


class Examples(CLIHarness):
    def test_tensor_preview_from_guide(self):
        guide = SKILL.read_text()
        section = guide.split("## Managed tensor calculations", 1)[1].split("\n## ", 1)[0]
        self.assertLess(section.index("nan gpu jobs capabilities --json"), section.index("1. Check locally"))
        for word in ("0.2.14", "Python 3.10", "numeric values", "float32", "--spot",
                     "--max-eur", "report.json", "job_state", "4,096", "arbitrary",
                     "billing_ended_at", "nonfinite_output", "decimal point", "0.35"):
            self.assertIn(word, section)
        script = section.split("```python\n", 1)[1].split("```", 1)[0]
        (self.home / "main.py").write_text(script)
        binary = [self.binary, "gpu", "jobs", "check-tensor", "main.py", "--json"]
        self.assertIn("nan " + " ".join(binary[1:]), section)
        result = subprocess.run(binary, cwd=self.home, timeout=10, capture_output=True,
                                env={**self.environment(), "PATH": os.environ["PATH"]})
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertIs(receipt["local_only"], True)
        self.assertEqual(receipt["operations"], 2)
        self.assertEqual(self.server.calls, [])

    def test_offline_bundle_example(self):
        command = next((part for part in SKILL.read_text().split("`")
                        if part.startswith("nan gpu jobs prepare-python main.py --input")), None)
        self.assertIsNotNone(command, "missing offline Python example")
        self.assertIn("--out PRIVATE_DIR/job.json", command)
        private = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="private folder ")))
        (self.home / ".config/nan/session.json").unlink()
        source = b"open('ran', 'x').close()\nraise SystemExit(123)\n"
        data = bytes(range(1, 9))
        (self.home / "main.py").write_bytes(source)
        (self.home / "input.bin").write_bytes(data)
        args = [arg.replace("PRIVATE_DIR", str(private)) for arg in shlex.split(command)]
        result = self.invoke(args)
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertIs(receipt["local_only"], True)
        bundle = private / "job.json"
        raw = bundle.read_bytes()
        self.assertEqual(receipt["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(receipt["output_bytes"], len(raw))
        self.assertEqual(json.loads(raw), {"version": 1, "source": source.decode(),
                                            "input_b64": base64.b64encode(data).decode()})
        self.assertNotIn("SystemExit", result.stdout + result.stderr)
        again = self.invoke(args)
        self.assertNotEqual(again.returncode, 0)
        self.assertEqual(bundle.read_bytes(), raw)
        self.assertIn(json.loads(again.stderr)["error"], ("invalid_arguments", "prepare_write_failed"))
        extra = private / "no-data.json"
        short = args[:5] + ["--out", str(extra), "--json"]
        self.assertEqual(self.invoke(short).returncode, 0)
        self.assertEqual(json.loads(extra.read_bytes())["input_b64"], "")
        (self.home / "main.py").write_bytes(b"bad\x00source")
        bad = self.invoke(args)
        self.assertNotEqual(bad.returncode, 0)
        self.assertEqual(json.loads(bad.stderr)["error"], "invalid_source")
        self.assertFalse((self.home / "job.json").exists())
        self.assertFalse((self.home / "ran").exists())
        self.assertFalse(self.server.calls)

    def test_publish_wait_stops_on_failed_job(self):
        command = next(part for part in SKILL.read_text().split("`")
                       if part.startswith("nan gpu jobs publish JOB_ID --wait"))
        argv = shlex.split(command.replace("JOB_ID", ID).replace("OWNER/NEW_NAME", "test/new"))
        self.server.response = {"job": {"id": ID, "status": "stopped", "model": "owner/base",
                                       "job": {"kind": "train"}, "job_state": "failed"}}
        env = self.environment()
        env.update(HF_TOKEN="fixture-write", PATH=os.defpath)
        result = subprocess.run([self.binary, *argv[1:]], cwd=self.home, env=env,
                                timeout=5, capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertNotIn("fixture-write", result.stderr)
        self.assertEqual(json.loads(result.stderr)["error"], "publication_not_started")
        self.assertEqual(self.server.calls, [(f"/api/gpu/jobs/{ID}", b"")])

    def test_status_uses_browser_session_without_another_request(self):
        self.server.response = {"currency": "eur", "available_micros": 751001, "deployments": []}
        result = self.invoke(["nan", "gpu", "status", "--json"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), self.server.response)
        self.assertEqual(self.server.calls, [("/api/gpu", b"")])

    def test_legacy_revoke_uses_endpoint_scope(self):
        self.server.response = {"ok": True}
        endpoint = "9ee028ee-264d-4c44-a8ac-d4080bf58f6e"
        command = next(part for part in SKILL.read_text().split("`")
                       if part.startswith("nan gpu keys revoke ") and "--endpoint" in part)
        ids = {"KEY_ID": ID, "ENDPOINT_ID": endpoint}
        result = self.invoke([ids.get(word, word) for word in shlex.split(command)])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.server.calls, [(f"/api/gpu/deployments/{endpoint}/keys/{ID}", b"")])

    def test_unknown_launch_outcome(self):
        self.server.response = {"deployment": {"id": "invalid"}}
        result = self.invoke(["nan", "gpu", "jobs", "launch", ID, "--max-eur", "1.25", "--json"])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("billing may have started", result.stderr)
        self.assertIn("nan gpu jobs ls", result.stderr)
        self.assertEqual([path for path, _ in self.server.calls], ["/api/gpu/jobs"])

    @unittest.skipUnless(os.name == "posix", "uses Ctrl-C on Unix")
    def test_interrupted_download(self):
        self.server.response = {"job": {"id": ID, "job_state": "done", "artifact_bytes": 64}}
        self.server.started = threading.Event()
        self.server.release = threading.Event()
        with subprocess.Popen(
            [self.binary, "gpu", "jobs", "download", ID, "--out", "result.tar"],
            cwd=self.home, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.environment(),
        ) as process:
            try:
                self.assertTrue(self.server.started.wait(timeout=5))
                process.send_signal(signal.SIGINT)
                process.communicate(timeout=3)
                self.assertNotEqual(process.returncode, 0)
            finally:
                self.server.release.set()
                if process.poll() is None:
                    process.kill()
        self.assertFalse((self.home / "result.tar").exists())
        self.assertEqual(list(self.home.glob(".nan-gpu-*")), [])

    def test_dataset_preflight_guidance(self):
        guide = SKILL.read_text()
        for term in ("at least two tokens", "<|", "startup charges", "chat markers", "prompt uniqueness and length after staging"):
            self.assertIn(term, guide)

    def test_export_choices(self):
        text = SKILL.read_text()
        for item in ("nan update", "0.2.9", "attention", "Inkling", "truncated",
                     "--adapter", "W4A16_NVFP4", "groups of 16", "128 × 128", "tensor_types", "quantization_unsupported"):
            self.assertIn(item, text)
        for fmt in "int8 nvfp4 gguf-q4_k_m gguf-q5_k_m gguf-q6_k gguf-q8_0 gguf-q4_0 gguf-q5_0 gguf-q3_k_m gguf-q2_k gguf-q4_k_s gguf-q5_k_s".split():
            self.assertIn(fmt,text)

    def test_publishing_and_training(self):
        text = SKILL.read_text()
        for item in ("--base-precision nf4", "QLoRA", "FP8", "AWQ", "GPTQ",
                     "nan gpu jobs publish", "--private-repo", "--confirm", "new private",
                     "HF_TOKEN", "128 to 4096", "truncated"):
            self.assertIn(item, text)

    def test_preflight_before_dataset(self):
        guide = SKILL.read_text()
        before = len(self.server.calls)
        self.assertNotIn("Inkling 2 Loop", guide)
        self.assertIn("GGUF, NVFP4, FP8, AWQ and GPTQ require", guide)
        self.assertIn("already exported in the agent's environment", guide)
        for model in ("google/gemma-4-31B-it", "google/gemma-4-26B-A4B-it", "thinkingmachines/Inkling-2-Mini"):
            command = next(part for part in guide.split("`")
                           if part.startswith("nan gpu jobs check ") and model in part)
            self.assertLess(guide.index(command), guide.index("nan gpu jobs upload"))
            kind = "abliterate" if "Inkling" in model else "finetune"
            self.server.response = {"eligible": True, "model": model, "job": {"kind": kind, "adapter": kind == "abliterate"},
                                    "requires_dataset": True, "restricted": False, "min_vram_gb": 80}
            result = self.invoke(shlex.split(command))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(json.loads(result.stdout)["requires_dataset"])
            path, raw = self.server.calls[-1]
            self.assertEqual(path, "/api/gpu/jobs/check")
            body = json.loads(raw)
            self.assertEqual(body["model"], model)
            self.assertEqual(body["job"]["kind"], kind)
            self.assertNotIn("data_id", body["job"])
            self.assertEqual(body["job"].get("adapter", False), kind == "abliterate")
        self.assertEqual(len(self.server.calls) - before, 3)

    def test_isolated_examples(self):
        guide = SKILL.read_text()
        section = guide.split("## Run an isolated GPU job", 1)[1].split("\n## ", 1)[0]
        script = section.split("```python\n", 1)[1].split("```", 1)[0]
        self.assertIn("torch", script)
        self.assertIn("print", script)
        self.assertIn("cuda", script)
        (self.home / "main.py").write_text(script)
        commands = [shlex.split(line.strip())
                    for line in section.split("```bash\n", 1)[1].split("```", 1)[0].splitlines()
                    if line.strip() and not line.strip().startswith("#")]
        self.assertTrue(commands)
        private_dir = tempfile.TemporaryDirectory(prefix="private isolated ")
        self.addCleanup(private_dir.cleanup)
        private = Path(private_dir.name)
        result = b"UNTRUSTED_RESULT_MARKER\x00\xff"
        result_hash = hashlib.sha256(result).hexdigest()
        state = {"sha": None, "starts": [], "ready_polls": 0, "stop_polls": 0,
                 "stopping": False}

        def job(status="ready", output_ready=True):
            return {"id": ID, "quote_id": ID, "runtime": "python", "sha256": state["sha"],
                    "status": status, "failure_code": "", "cost_micros": 124000,
                    "max_micros": 342000, "output_ready": output_ready}

        def route(path, data):
            if path == "/api/gpu/jobs/capabilities":
                return {"version": 1,
                        "managed": {"available": True,
                                    "kinds": ["train", "finetune", "simulation", "abliterate", "quantize", "tensor"],
                                    "spot": True, "on_demand": True},
                        "python": {"available": True, "reason": ""},
                        "docker": {"available": False, "reason": "isolation_unavailable"}}
            if path == "/api/gpu/jobs/isolated/quote":
                body = json.loads(data)
                self.assertEqual(set(body), {"runtime", "bundle_b64", "sha256"})
                self.assertEqual(body["runtime"], "python")
                raw = base64.b64decode(body["bundle_b64"], validate=True)
                self.assertEqual(body["bundle_b64"], base64.b64encode(raw).decode())
                digest = hashlib.sha256(raw).hexdigest()
                self.assertEqual(body["sha256"], digest)
                self.assertEqual(json.loads(raw)["source"], script)
                state["sha"] = digest
                return {"quote_id": ID, "runtime": "python", "sha256": digest, "gpu": "L4",
                        "region": "Europe", "hourly_micros": 450000, "max_micros": 342000,
                        "expires_at": "2026-12-01T10:00:00Z", "timeout_seconds": 70}
            if path == "/api/gpu/jobs/isolated/start":
                body = json.loads(data)
                self.assertEqual(body, {"quote_id": ID, "max_micros": 342000})
                state["starts"].append(body)
                return job("provisioning", output_ready=False)
            if path == "/api/gpu/jobs/isolated":
                return {"jobs": [job()]}
            if path == f"/api/gpu/jobs/isolated/{ID}":
                if state["stopping"]:
                    state["stop_polls"] += 1
                    status = "stopping" if state["stop_polls"] == 1 else "stopped"
                    return job(status)
                state["ready_polls"] += 1
                return job("ready", output_ready=state["ready_polls"] > 1)
            if path == f"/api/gpu/jobs/isolated/{ID}/output":
                return {"output_b64": base64.b64encode(result).decode(), "sha256": result_hash}
            raise AssertionError(f"unexpected isolated path {path}")

        self.server.route = route
        new_file = self.home / "saved-result.bin"
        replacements = {"QUOTE_ID": ID, "JOB_ID": ID, "NEW_FILE": str(new_file),
                        "PRIVATE_DIR": str(private), "APPROVED_MAX_MICROS": "342000"}
        output_payload = None
        for command in commands:
            with self.subTest(command=command):
                argv = []
                for word in command:
                    for placeholder, value in replacements.items():
                        word = word.replace(placeholder, value)
                    argv.append(word)
                is_get = command[:5] == ["nan", "gpu", "jobs", "isolated", "get"]
                for _ in range(5 if is_get else 1):
                    outcome = self.invoke(argv)
                    self.assertEqual(outcome.returncode, 0, outcome.stderr)
                    payload = json.loads(outcome.stdout)
                    self.assertNotIn("UNTRUSTED_RESULT_MARKER", outcome.stdout + outcome.stderr)
                    self.assertNotIn(str(new_file), outcome.stdout + outcome.stderr)
                    if command[:5] == ["nan", "gpu", "jobs", "isolated", "output"]:
                        output_payload = payload
                        state["stopping"] = True
                    if not is_get:
                        break
                    done = (payload["status"] in ("stopped", "failed") if output_payload is not None
                            else payload["output_ready"] or payload["status"] == "failed")
                    if done:
                        break
        self.assertEqual(payload["status"], "stopped")
        self.assertEqual(len(state["starts"]), 1)
        self.assertEqual(state["ready_polls"], 2)
        self.assertEqual(state["stop_polls"], 2)
        self.assertEqual(new_file.read_bytes(), result)
        self.assertEqual(output_payload, {"id": ID, "output_bytes": len(result), "sha256": result_hash})
        paths = [path for path, _ in self.server.calls]
        self.assertEqual(paths, [
            "/api/gpu/jobs/capabilities",
            "/api/gpu/jobs/isolated/quote",
            "/api/gpu/jobs/isolated/start",
            f"/api/gpu/jobs/isolated/{ID}",
            f"/api/gpu/jobs/isolated/{ID}",
            f"/api/gpu/jobs/isolated/{ID}/output",
            f"/api/gpu/jobs/isolated/{ID}",
            f"/api/gpu/jobs/isolated/{ID}",
        ])

    def test_examples(self):
        # Fenced non-isolated examples are independent, non-billable quote previews only.
        guide = SKILL.read_text()
        before, rest = guide.split("## Run an isolated GPU job", 1)
        after = rest.split("\n## ", 1)[1]
        lines = [line.strip() for block in (before + after).split("```bash\n")[1:]
                 for line in block.split("```")[0].splitlines()
                 if line.strip() and not line.strip().startswith("#")]
        examples = [shlex.split(line) for line in lines]
        for example in examples:
            self.assertTrue(example[:3] == ["nan", "gpu", "quote"] or
                            example[:4] == ["nan", "gpu", "jobs", "quote"], example)
        self.assertTrue(examples)
        kinds = set()
        exports = set()
        simulations = {}
        for example in examples:
            with self.subTest(example=example):
                self.server.response = {"currency": "eur", "quotes": [
                    {"id": ID, "max_cost_micros": 751001, "recovery": "none"}]}
                if "--resume-from" in example:
                    self.server.response["quotes"][0]["job"] = {
                        "kind": "finetune", "resume_from": ID,
                        "resume_step": 1017, "resume_file": ID,
                        "resume_fingerprint": "ab" * 32,
                    }
                argv = [ID if word in ("DATA_ID", "JOB_ID") else word for word in example]
                self.server.calls.clear()
                result = self.invoke(argv)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), self.server.response)
                self.assertEqual(len(self.server.calls), 1)
                path, data = self.server.calls[0]
                self.assertIn(path, ("/api/gpu/jobs/quotes?regions=2", "/api/gpu/quotes?regions=2"))
                body = json.loads(data)
                self.assertIn(body["minutes"], range(5, 121))
                self.assertEqual(body["billing_mode"], "allocation")
                job = body.get("job", {})
                if job.get("resume_from"):
                    self.assertEqual(body["min_checkpoint_step"], 1017)
                    self.assertNotIn("allow_stale_checkpoint", body)
                    self.assertEqual(job, {"kind": job["kind"], "resume_from": ID})
                    self.assertNotIn("model", body)
                    kinds.add("resume")
                else:
                    kinds.add(job.get("kind", "endpoint"))
                    if job.get("kind") == "quantize":
                        exports.add(job.get("quantization", "int8"))
                        if job.get("quantization") in ("awq", "gptq"):
                            self.assertEqual(job.get("data_id"),ID)
                    if job.get("base_precision"):
                        self.assertEqual(job["kind"], "finetune")
                        exports.add(job["base_precision"])
                    if job.get("kind") == "abliterate" and job.get("adapter"):
                        exports.add("adapter")
                    if job.get("kind") == "simulation":
                        spot = body.pop("spot", False)
                        simulations[spot] = body
        self.assertEqual(exports, {"adapter", "int8", "gguf-q4_k_m", "nvfp4", "fp8", "nf4", "awq", "gptq"})
        self.assertEqual(simulations.keys(), {False, True})
        self.assertEqual(simulations[False], simulations[True])
        self.assertEqual(kinds, {"endpoint", "train", "finetune", "quantize",
                                 "simulation", "abliterate", "resume"})


if __name__ == "__main__":
    unittest.main()
