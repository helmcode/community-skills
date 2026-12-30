# NaN community skills

Teach your coding agent how to use NaN tools. [Browse all skills](skills/) or start with a GPU price comparison.

## nan-gpu

Use [nan-gpu](skills/nan-gpu/SKILL.md) with any agent that can run shell commands. It helps you check a model, compare GPU offers and follow a job from launch to download.

Try an offline comparison with [CLI 0.2.20+](https://nan.builders/docs/cli-install) before signing in. Run `nan gpu engines` or give your agent this prompt.

> Use nan-gpu and `nan gpu engines --json` to decide whether an existing GGUF model can accept a LoRA and image input. Explain the trade-off and suggest an alternative. Stay offline and do not rent a GPU.

The agent should explain that GGUF accepts neither LoRA nor images and suggest checking a compatible Safetensors model with vLLM. See the [engine comparison](https://nan.builders/docs/dedicated-gpu#inference-engines). For an online test, start with a simulation quote. It needs no model, dataset or GPU allocation.

With CLI 0.2.23+ the skill can also preview assistant-only training data, serve your completed LoRA directly, compare it against its base using `--paired` on one GPU, and check the settled rental cost. Start with a read-only request.

> Check whether my existing LoRA endpoint can compare its adapter and base on one GPU. Explain what data would leave my computer and how you would verify the cost. Do not send prompts, change the endpoint or spend credits.

For longer projects, [GPU Machines](skills/nan-gpu/references/machines.md) keeps a PyTorch job, Blender Cycles render or Unreal render running after you close your laptop. Prepare a project offline on macOS or Linux with CLI 0.2.33+ for PyTorch, 0.2.38+ for Blender, 0.2.46+ for local Unreal Editor or packaged builds, or 0.2.50+ for remote Movie Render Queue with a privately configured, licensed Linux Unreal Engine 5.9 editor. With CLI 0.2.52+ you can also [save a file between rentals](skills/nan-gpu/references/machines.md#keep-files-between-rentals) or reuse a packed project without downloading it.

> Use nan-gpu to prepare ./experiment for GPU Machines. Check how it would restore a checkpoint and show me the file manifest and size. Stay offline. Do not execute code, upload files or rent a GPU.

> Use nan-gpu to prepare a one-frame CUDA test for ./scene.blend. Check the camera and packed assets, then show me how to verify the GPU and rendered image. Stay offline and wait for approval before executing code or sharing files.

> Use nan-gpu to plan a local Movie Render Queue job for Hall.uproject, then check whether my Linux build can render a sequence on GPU Machines. Stay offline. Show me one batch and its storage requirements before executing or uploading anything.

> Use nan-gpu to prepare two shots from my editable SignalLab project for one remote Movie Render Queue rental. Stay offline. Show me which assets and caches would leave my computer, how to verify each shot and what happens if one fails. Do not execute, upload or rent.

For a hosted run, ask the agent to check `nan gpu machines capabilities --json` first. You can [approve one work plan](skills/nan-gpu/references/machines.md#approve-one-work-plan) covering the reviewed files shared with an external host, one rental on your terms, the commands to run and the results to save and download. Keep the machine or rental ID to reconnect.

With CLI 0.2.57+, [reusable sessions](skills/nan-gpu/references/machine-sessions.md) start a pause after 10 idle minutes. Idle time and saving can cost money. You can also authorize one immediate switch to a matching host before purchase if the quoted host disappears. For example, after reviewing the project and scripts you could ask the agent to do the following.

> Run the two reviewed Blender steps in one session. You may share this archive and both scripts with the external GPU host. Show me the GPU, region, duration and spending limits together before renting. Include the option to try one matching host at the same price if this one disappears. Once approved, run both steps, pause, verify release and download my results.

### 1. Set up the CLI

[Install the NaN CLI](https://nan.builders/docs/cli-install) where your agent runs. For offline work, skip sign-in. For hosted work, start sign-in from your own terminal, finish in the browser and verify access.

```bash
nan auth login
nan gpu status --json
```

The agent uses that session when it runs the CLI. Keep the output private. The session can spend GPU credits and manage dedicated keys, so only use it in a trusted project. Connect private or gated repositories in [Dedicated GPU](https://cloud.nan.builders/gpu) with a Hugging Face token that has read access. Never paste tokens into agent chat.

### 2. Install in your project

Review the [skill instructions](https://github.com/helmcode/community-skills/tree/main/skills/nan-gpu) first. If your agent supports Agent Skills, run this command from the project root with Node.js and npx installed.

```bash
npx skills add https://github.com/helmcode/community-skills/tree/main/skills/nan-gpu
```

Select your agent and project scope when prompted. For manual setup, copy the entire `skills/nan-gpu` directory, including `references/`, into your agent's project skills folder. If your agent has no skill loader, point it to the local `SKILL.md` and ask it to follow the linked guides as needed.

Reopen the agent in your project. Check that it can read the skill and run `nan gpu --help`. For hosted work, have it check `nan gpu status --json` privately in the same environment as your signed-in CLI. Never copy session files or API keys into a project.

Ask in plain language for a quote before spending any credit.

> Use nan-gpu to compare five-minute Spot and on-demand quotes for a Brownian motion simulation in Europe with 100 steps and seed 7. Show the total EUR caps and expiry. Do not launch.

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
