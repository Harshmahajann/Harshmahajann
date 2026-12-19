# Keeping the profile consistent

The profile page (`README.md`) and every graphic in `assets/` are generated. Edit the sources, not the output.

| To change | Edit |
|---|---|
| Name, headline, subtitle | `portfolio/projects.json` → `profile` |
| Featured project cards and text | `portfolio/projects.json` → `featured` |
| The short "More on GitHub" list | `portfolio/projects.json` → `more` |
| About, Toolkit and other prose | `portfolio/README.template.md` |
| Colours, layout, card design | `tools/build.py` (palette `C` at the top) |

Pushing a change to any of these runs `.github/workflows/build-profile.yml`, which regenerates the SVGs and README and commits them.

## Adding a finished project

1. Make sure the repository is public, has a README and a one-line description, and that every number you quote is reproducible from it.
2. Add an entry to `featured` (at most three or four) or `more`. Fields: `id` (file name), `repo`, `kicker`, `title`, `subtitle`,
   `metric`, `metric_label`, `metric_note`, `tags` (up to five), `motif` (`graph`, `forecast` or `bars`), `summary`, `note`.
3. Push. Copy `assets/projects/<id>.svg` into the project repository and put it at the top of its README so the two match.
4. Pin it on the profile (Customize your pins) in place of the weakest of the six.

Locally: `python -m pip install fonttools` then `python tools/build.py --no-stats`.

## Rules

- Quote only results the project's own files can reproduce. Say "team project" for team work and name what you did.
- Keep it calm: one banner, a few cards, no visitor counters, streaks or animated text.
- Statistics are off (`show_stats: false`) until they say something useful; set it to `true` to add the generated stats card.
