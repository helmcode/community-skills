# NaN community skills

Teach your coding agent how to use NaN tools. [Browse all skills](skills/) or start with a GPU price comparison.

## nan-gpu

Use [nan-gpu](skills/nan-gpu/SKILL.md) with your favorite agent that supports Agent Skills and shell commands to check a model, compare GPU offers and follow a job from launch to download.

Try an offline comparison with [CLI 0.2.20+](https://nan.builders/docs/cli-install) before signing in. Run `nan gpu engines` or give your agent this prompt.

> Use nan-gpu and `nan gpu engines --json` to decide whether an existing GGUF model can accept a LoRA and image input. Explain the trade-off and suggest an alternative. Stay offline and do not rent a GPU.

The agent should explain that GGUF accepts neither LoRA nor images and suggest checking a compatible Safetensors model with vLLM. See the [engine comparison](https://nan.builders/docs/dedicated-gpu#inference-engines). For an online test, start with a simulation quote. It needs no model, dataset or GPU allocation.

With CLI 0.2.23+ the skill can also preview assistant-only training data, serve your completed LoRA directly, compare it against its base using `--paired` on one GPU, and check the settled rental cost. Start with a read-only request.

> Check whether my existing LoRA endpoint can compare its adapter and base on one GPU. Explain what data would leave my computer and how you would verify the cost. Do not send prompts, change the endpoint or spend credits.

For longer projects, [GPU Machines](skills/nan-gpu/references/machines.md) runs a multi-file PyTorch program after you close your laptop. Hosted execution is a limited pilot. Anyone with CLI 0.2.33+ on macOS or Linux can prepare a project offline.

> Use nan-gpu to prepare ./experiment for GPU Machines. Check how it would restore a checkpoint and show me the file manifest and size. Stay offline. Do not execute code, upload files or rent a GPU.

For a hosted run, ask the agent to check `nan gpu machines capabilities --json` first. Approve sharing the reviewed files separately from approving a rental. Keep the machine ID to reconnect. Install the entire skill directory, including `references/`.

### 1. Sign in

[Install the NaN CLI](https://nan.builders/docs/nan-cli) on the machine where your agent runs. In your own terminal, complete sign-in in the browser and verify access.

```bash
nan auth login
nan gpu status --json
```

The agent uses that session when it runs the CLI. Keep the output private. The session can spend GPU credits and manage dedicated keys, so only use it in a trusted project. Connect private or gated repositories in [Dedicated GPU](https://cloud.nan.builders/gpu) with a Hugging Face token that has read access. Never paste tokens into agent chat.

### 2. Install in your project

Review the [skill instructions](https://github.com/helmcode/community-skills/tree/main/skills/nan-gpu) first. Run the command for your agent from the project root using Node.js and npx. Choose project scope if prompted. Reopen the agent in that directory.

#### Codex

```bash
npx skills add https://github.com/helmcode/community-skills/tree/main/skills/nan-gpu -a codex
```

```text
$nan-gpu Check my project for GPU Machines compatibility offline. Explain how to save and restore progress. Do not execute code, upload files or rent a GPU.
```

#### Claude Code

```bash
npx skills add https://github.com/helmcode/community-skills/tree/main/skills/nan-gpu -a claude-code
```

In [Claude Code](https://code.claude.com/docs/en/skills), type the following in chat.

```text
/nan-gpu Compare five-minute Spot and on-demand quotes for a Brownian motion simulation in Europe. Use 100 steps and seed 7. Show the total EUR caps and expiry. Do not launch.
```

#### Pi

```bash
npx skills add https://github.com/helmcode/community-skills/tree/main/skills/nan-gpu -a pi
```

[Pi](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/skills.md) loads project skills after you trust the project. Type the following in chat.

```text
/skill:nan-gpu Compare five-minute Spot and on-demand quotes for a Brownian motion simulation in Europe. Use 100 steps and seed 7. Show the total EUR caps and expiry. Do not launch.
```

#### OMP and other agents

With a local copy of this repository, start OMP from its root and load the skill explicitly.

```bash
omp --skill ./skills/nan-gpu/SKILL.md -p "Use nan-gpu to compare five-minute Spot and on-demand simulation quotes in Europe with 100 steps and seed 7. Show the total EUR caps and expiry. Do not launch."
```

For other agents, install the `skills/nan-gpu` directory in the project skill location supported by the agent. Verify that the agent loads `SKILL.md` and can run `nan gpu --help` and privately check `nan gpu status --json` in the same environment as your signed-in CLI. Start with the price-only prompt above. Do not copy session files or API keys into a project.

### 3. Review the offer

Expect an available GPU, count, region, hourly price, maximum total and expiration for each offer. Spot may be interrupted. If a mode has no capacity, the agent should say so. A quote reserves no credit.

To launch, choose one offer and explicitly approve its workload and maximum EUR total. Startup and release count toward the total. If the quote expires, ask for a fresh quote and review its terms before proceeding. Duplicate allocations are billed separately. After an interrupted launch request, ask the agent to check for an existing allocation first. Save results promptly. Artifacts expire after 24 hours.

### More requests to try

| Goal | Ask your agent |
| --- | --- |
| [GPU Machines](https://nan.builders/docs/dedicated-gpu-machines) | Find my existing run by its quote ID. Check the latest confirmed checkpoint and report cost and expiry. Do not stop or start anything. |
| [Private endpoint](https://nan.builders/docs/dedicated-gpu) | Check whether my model and LoRA adapter are compatible. Compare 15-minute quotes. Stop before deployment. |
| [Fine-tuning](https://nan.builders/docs/dedicated-gpu-training) | Validate my local JSONL without printing examples. Explain the difference between updating every weight and training an adapter. Ask before uploading. |
| [Quantization](https://nan.builders/docs/dedicated-gpu-quantization) | Price an INT8 export and explain how to measure reconstruction error. Do not launch. |
| [Simulation](https://nan.builders/docs/dedicated-gpu-simulation) | Compare the mean squared displacement in my finished report with the prediction at one second. |
| [Abliteration](https://nan.builders/docs/dedicated-gpu-abliteration) | Check model and prompt-pair requirements. Plan a held-out evaluation of legitimate requests and quality before spending anything. |
