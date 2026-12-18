"""Exercise the examples against a nan binary and an isolated local API.

NAN_CLI_BINARY=/path/to/nan python3 tests/test_nan_gpu.py
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

SKILL = Path(__file__).resolve().parents[1] / "skills/nan-gpu/SKILL.md"
ID = "7c20d5b9-4add-4716-834b-eaab7f39a908"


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
        response = self.server.response
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(response).encode())

    do_POST = do_GET = do_DELETE = request_gpu


class AgentGuide(unittest.TestCase):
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
        self.assertIn("always STOP regardless of the response", discovery)
        for keyword in ("managed.available", "managed.spot", "managed.on_demand", "nan gpu jobs capabilities --json", "managed.kinds", "isolation_unavailable",
                        "python.available", "docker.available", "Do not upload", "STOP"):
            self.assertIn(keyword, discovery)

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
        self.assertIn("your favorite agent", readme)
        self.assertIn("omp --skill", readme)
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
        for agent, command in (("claude-code", "/nan-gpu"), ("pi", "/skill:nan-gpu")):
            self.assertIn(f"npx skills add {source} -a {agent}", guide)
            self.assertIn(command, guide)
        self.assertIn("nan gpu status --json", guide)


@unittest.skipUnless(os.environ.get("NAN_CLI_BINARY"), "requires a local nan binary")
class Examples(unittest.TestCase):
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

    def test_examples(self):
        # The fenced examples are independent, non-billable previews only.
        examples = [shlex.split(line) for block in SKILL.read_text().split("```bash\n")[1:]
                    for line in block.split("```")[0].splitlines() if line.strip()]
        self.assertTrue(examples)
        kinds = set()
        exports = set()
        simulations = {}
        for example in examples:
            with self.subTest(example=example):
                self.server.response = {"currency": "eur", "quotes": [
                    {"id": ID, "max_cost_micros": 751001, "recovery": "none"}]}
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
