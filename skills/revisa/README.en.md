# revisa

*[Léelo en español](README.md)*

A Claude Code skill that reviews a website, and its code if there is any, and tells you in plain words whether you can trust it. It is made for people who don't code.

It checks five things (six with Search Console) and gives each a traffic light:

- **Works:** that it builds and its automatic checks pass, that the https certificate is not about to expire, and that there are no broken links.
- **Security:** keys written in the code, libraries with published flaws, browser protections, private files anyone can download, private areas visible without signing in, and whether someone can send email pretending to be your domain.
- **Privacy:** whether the site tracks visitors before they accept cookies.
- **Speed:** Lighthouse on mobile and, optionally, the speed your real visitors get.
- **Accessibility:** what fails for people using a keyboard or a screen reader.
- **Google** (optional): whether fewer visits come from Google Search, and why: pages Google stopped showing, or searches where they dropped positions.

For each problem it says what it means, how urgent it is and how to fix it. If you ask, it opens a PR with the fix, and later checks whether the fix worked.

```
Verdict: 🟡 It is fine; there are 2 things to fix when convenient.

|                  |                                                                |        |
| 🟢 Works         | 2 of 2 checks green; certificate valid for 83 more days; 291 internal links fine | same |
| 🟡 Security      | no keys in the code; private areas locked; 1 notice           | same   |
| 🟢 Privacy       | no tracking before cookie consent                             | same   |
| 🟢 Speed         | 88-99 on 5 pages                                              | same   |
| 🟡 Accessibility | 95 on 5 pages; 1 failure                                      | 1 new  |
```

## Install

It lives in [helmcode/community-skills](https://github.com/helmcode/community-skills). Clone the repo and link the skill into Claude Code's skills folder:

```bash
git clone https://github.com/helmcode/community-skills
ln -s "$PWD/community-skills/skills/revisa" ~/.claude/skills/revisa
```

On Windows, instead of `ln -s`: `mklink /J %USERPROFILE%\.claude\skills\revisa community-skills\skills\revisa`.

You need Node 22 or later and Chrome or Chromium. Optional: `gh` signed in (to read GitHub CI) and `uv` (to check Python libraries).

## Use

In Claude Code:

```
/revisa example.com
/revisa PR 12
can I trust this PR?
```

Claude answers in your language. The first time it reviews a site, the skill asks what it needs and keeps what it learns in `~/.revisa/<domain>.*`: which pages to measure, which areas are private, how the site is published, and the review history. Next time it tells you what changed since the last one.

The scripts also work on their own, without Claude:

```bash
node scripts/revisa.mjs --url https://example.com --repo ./my-site --propia --idioma en
node scripts/capturas.mjs https://example.com ./screenshots /,/pricing   # phone and computer screenshots
```

The options are at the top of each script. (The code and option names are in Spanish; the report is in the language you pick.)

## Let it review itself

`loop/` has two GitHub Actions workflows:

- **On every PR:** when the preview is ready, it leaves a comment with the traffic light, marks what the PR adds compared with production, and shows screenshots of production and the PR.
- **Every week and after every release:** it reviews the production site and, only if something changes, says so in an issue.

They download a published version of revisa, so there is nothing to copy into your repo. They use no AI and no API keys. Set `IDIOMA: en` for English comments. How to install them: [`loop/README.md`](loop/README.md).

To close the loop, `scripts/arreglos.mjs` has Claude Code open PRs with the safe fixes for what that issue lists, once a week and from your own computer. It never merges them. Once one is published, the next production review says whether it worked, and the next round of fixes takes that into account.

## Real-visitor speed

Create a [free PageSpeed Insights API key](https://developers.google.com/speed/docs/insights/v5/get-started) and store it in the `PSI_API_KEY` environment variable, or in a repo secret with that name if you use the loop. With it, `--campo` adds Chrome's data on real visits from the last 28 days.

## To see what happens in Google

Create a service account in Google Cloud, download its JSON key and add its email as a user of your Search Console property. Then put the JSON's path in the site's config (`"searchConsole": { "credenciales": "<path>" }`) or in the `GSC_CREDENTIALS` variable (the JSON's content in a repo secret, if you use the loop). The report then adds a "Google" row with the visits from Google Search in the last four weeks against the four before and, for the pages losing the most, the reason.

## What it does and doesn't do

- Without `--propia` it only runs passive checks: Lighthouse, headers, links, DNS and public pages. Active probes (looking for exposed files and requesting private areas without a session) only run on your own sites.
- It reads the code with `git` without touching your checkout. It installs nothing to check libraries: the lockfile is enough.
- It never merges PRs or publishes anything unless you ask.
- The privacy check looks at what happens when the home page opens without touching anything. It is not a legal audit.

## Testing the skill

```bash
node evals/ejecutar.mjs                  # the test sites (the script)
node evals/ejecutar.mjs --sin-navegador  # without the ones that need Chrome
node evals/criterio.mjs                  # Claude's judgement (needs the claude CLI)
```

`ejecutar.mjs` serves eight sites with problems planted on purpose and checks that the script finds everything it should and nothing more. Some are full of traps that must not fire: example keys, `.env.example`, keys that are public by design. If you add a check, add its test site too.

`criterio.mjs` tests Claude's part: given script reports and some context, it asks for the final report and grades it against the skill's rules (no red for what is not urgent, brand colours left to you, no padding when everything is green, answering in your language…). Run it if you change `SKILL.md`.

## Languages

The report texts live in `scripts/idiomas/` (`es.mjs` and `en.mjs`). To add a language, copy one, translate it and use `--idioma <code>`.

## License

MIT. See [LICENSE](../../LICENSE).
