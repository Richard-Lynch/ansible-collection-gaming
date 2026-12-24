<!-- Seeded by template-core: this file is yours. -->
# AGENTS.md

Rules for any agent working in ansible-collection-gaming.

## Find your way: REPO.md → PURPOSE.md → MODULE.md

Read the docs before the code. Three kinds of doc describe this repo, each with validated YAML
frontmatter (a flat subset: `key: value` or `key: [a, b]`, one per line):

- **`REPO.md`** (root): what the repo is, its stacks and entrypoints, and an index of every
  directory and module (between the `dk:index` markers; generated, never edited by hand).
- **`PURPOSE.md`** (every top-level directory): what the directory is for, who owns it (`template`
  or `project`) and whether it is committed.
- **`MODULE.md`** (every module of a layer that has them; the layer's doc says where they live):
  what the module does, its status, the interfaces it serves and `depends_on`, the other modules
  it may import.

Then the template's docs: [`docs/template/README.md`](docs/template/README.md) lists this repo's
layers (the core, and each stack or service it has), each with its doc in `docs/template/`.

## Rules

- **`make <target>` is the only entrypoint**, on the host and inside the devcontainer alike: on the
  host it runs the target in this checkout's devcontainer (starting or rebuilding it if needed).
  Never install tools on the host. `make check` is the gate: run it before declaring work done.
- **Git:** edit, commit and push from the host; the hooks run in the devcontainer. Work on a branch
  and open a PR (`gh pr create`): `main` only accepts squash-merged PRs with green CI.
- **Lifecycles** (add a stack or module, take a template release, clean up...) are listed in
  `docs/template/lifecycles.md`, each with its make target and the `.claude/skills/template-*`
  skill that drives it: use them rather than the tools underneath.
- **Is it the template's problem?** If a failure involves a file headed `managed by template-core`
  or `Seeded by template-core`, `dk`, the make bridge, a hook, the devcontainer, CI or a Renovate
  preset, or began with a template update, `make template-why FILE=<path>` says whose it is. Don't
  patch an owned file: report it with the `template-friction` skill (`make friction`), and work
  around it only in a project-owned place, with a comment linking the issue.
- **Layers:** before changing a layer's files, read its doc in `docs/template/` (the index above
  lists them): its targets, its patterns and its rules for agents, which add to these.
- Every development operation is a make target (`make` lists them). Add this project's own to
  `project.mk`, with a `## ` description; never edit the template-owned `Makefile` or a `layer.mk`.
- **Ownership.** Files headed `managed by template-core` are the template's: never edit them here;
  change the template and take it with `make update`. Files headed `Seeded by template-core` (this
  one, README.md, REPO.md, each layer's config overlays) were written once and
  are yours. Answers change through `make update ARGS="-d <question>=<value>"`.
- Scripts are Python (stdlib where possible); shell only where clearly better.
- Session output and scratch files go in `logs/` (gitignored); local datasets in `data/`. For a
  one-off command or script, `make run ARGS="<command>"` (docs/template/core.md).
- A target gets a setting or a secret from the host only if `project.mk` declares it
  (docs/template/core.md): a secret by where 1Password keeps it, never by its value.
