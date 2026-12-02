# Agent Skills

A public catalog of reusable Agent Skills.

## What Is Here

Each skill lives in `skills/<skill-name>/` and is centered on `SKILL.md`.

`SKILL.md` is the portable contract. Files under `agents/` are optional adapters for specific runtimes.

Current public skills:

- `commit-practices`
- `disponibilidad-turnos-cmo`
- `mcp-builder`
- `openai-docs`
- `opencode-share-reader`
- `prepare-plan-implementation`
- `virtualenv-first`

## Layout

```text
skills/
  <skill-name>/
    SKILL.md
    agents/
    scripts/
    references/
    assets/
scripts/
  quick_validate.py
  validate_skills.py
```

Only `SKILL.md` is required. The other folders are optional.

## Use With skills.sh

Install from GitHub:

```bash
npx skills add gdebenedetti/skills --list
```

Install one specific skill:

```bash
npx skills add gdebenedetti/skills --skill commit-practices
npx skills add gdebenedetti/skills --skill disponibilidad-turnos-cmo
npx skills add gdebenedetti/skills --skill mcp-builder
npx skills add gdebenedetti/skills --skill openai-docs
npx skills add gdebenedetti/skills --skill opencode-share-reader
npx skills add gdebenedetti/skills --skill prepare-plan-implementation
npx skills add gdebenedetti/skills --skill virtualenv-first
```

Install the whole public catalog:

```bash
npx skills add gdebenedetti/skills --skill '*' --yes
```

If you already cloned the repository locally, the same commands also work with the current directory:

```bash
npx skills add . --list
npx skills add . --skill commit-practices
npx skills add . --skill disponibilidad-turnos-cmo
npx skills add . --skill mcp-builder
npx skills add . --skill openai-docs
npx skills add . --skill opencode-share-reader
npx skills add . --skill prepare-plan-implementation
npx skills add . --skill virtualenv-first
```

## Contributing

See [CONTRIBUTING.md](./CONTRIBUTING.md).

Every new or changed skill must pass both checks:

1. `python scripts/validate_skills.py`
2. Editorial review guided by Anthropic `skill-creator`

## Licensing

Unless a skill includes its own license file, repository content is available under the MIT license in [LICENSE](./LICENSE).

Some bundled skills may preserve their original license where required. For example, `skills/mcp-builder/` includes its own `LICENSE.txt`.

## Publishing Checklist

- Keep the repository description neutral and agent-agnostic.
- Use generic GitHub topics such as `agent-skills`, `ai-agents`, `prompt-engineering`, and `developer-tools`.
- Confirm the GitHub Community Profile is complete before making the repository public.
