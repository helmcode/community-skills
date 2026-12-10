# The loop: so the web reviews itself

Two GitHub Actions workflows that run `scripts/revisa.mjs` with no one launching it. They use no AI or API keys: only Node and the Chrome that GitHub's machines already have.

| Workflow | When | What it does |
| --- | --- | --- |
| `revisa-pr.yml` | after the PR preview is published | reviews the preview and the PR code, compares them with production and leaves the traffic light as a PR comment (one per PR, updated on each push), with screenshots of production and of the PR on a phone and a computer |
| `revisa.yml` | every Monday and after every release to production | reviews the production web, saves the history in the `revisa-historial` branch, checks whether the merged fix PRs worked and, **only if something changed**, says so in an issue labelled `revisa` |

Both download a published version of revisa (`REVISA_VERSION: revisa-v1.1.0`, a tag of helmcode/community-skills): nothing to copy into your repo, and updating is changing that number.

## Install it

1. Add a `.revisa.json` at the repo root with the pages to measure and the private areas (format in `SKILL.md`, section 2). The workflows read nothing else.
2. Copy the two workflows into `.github/workflows/` and change the values marked `⚙`:
   - in `revisa-pr.yml`: the name of the workflow that publishes the preview, the preview URL with `{N}` in place of the PR number, the production URL and the pages to screenshot;
   - in `revisa.yml`: the production URL, the name of the workflow that publishes it and, if it does not always publish to production, the job that does;
   - in both, `IDIOMA` (`es` or `en`) for the language of the comments.
3. Optional secrets:
   - `PSI_API_KEY`, a [free PageSpeed Insights key](https://developers.google.com/speed/docs/insights/v5/get-started), to add the speed real visitors see;
   - `GSC_CREDENTIALS`, the JSON of a Google Cloud service account added as a user of the site's Search Console property, to add the traffic from Google and the pages that lose it (and why).

`workflow_run` workflows only run once they are on the main branch: they start working after the merge.

The screenshots are kept in a `revisa-capturas` branch (one folder per PR) so the comment can show them. In a private repo only people with access to it can see them.

## Fixes that open themselves, and are checked

The workflows only look. To also get PRs with the fixes, `scripts/arreglos.mjs` runs Claude Code over the open `revisa` issue: it picks the safe fixes, opens one PR per topic (never merges) and leaves a summary in the issue. It runs on your own computer, with your `gh` and `claude` sessions, in a temporary clone it deletes afterwards:

```bash
node scripts/arreglos.mjs --dominio example.com --prueba   # a dry run: says which PRs it would open
node scripts/arreglos.mjs --dominio example.com            # the real thing
```

Schedule it once a week. On Windows (it catches up when the computer is turned on again if it was off):

```powershell
$a = New-ScheduledTaskAction -Execute (Get-Command node).Source -Argument '"<path>\scripts\arreglos.mjs" --dominio example.com'
$t = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Tuesday -At 9am
Register-ScheduledTask -TaskName "revisa arreglos example.com" -Action $a -Trigger $t -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable)
```

On macOS or Linux, a `crontab` line: `0 9 * * 2 node <path>/scripts/arreglos.mjs --dominio example.com`.

Each fix PR carries the label `revisa-arreglo` and, at the end of its description, the ids of what it fixes (`<!-- revisa-arreglo: id -->`). Once it is published, the next production pass says whether it worked (✅ the problem is gone, ❌ it is still there) and saves it in the history, and the next agent run reads it to try something else instead of repeating what failed. The instructions it follows are in `loop/arreglos.md`; the same text works as the prompt of a Claude scheduled task in the cloud if you prefer that.

If your repo has no previews per PR, point `PREVIEW_URL` at production and add `--lighthouse off`: it reviews the PR code and the production web.
