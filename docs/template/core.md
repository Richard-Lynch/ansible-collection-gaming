# The core (template-core)

<!-- managed by template-core: updated with the template; put your own notes elsewhere in docs/. -->

Every repo from template-core has the core; each other layer (a stack such as python or web, a
service such as db) adds its own directory, make file and doc ([README.md](README.md) lists the
ones this repo has).

## What it is

| Area or file | What it holds |
| --- | --- |
| `Makefile`, `make/` | the composite targets and the bridge that runs every target in the devcontainer |
| `project.mk` | this project's own targets, and the [settings and secrets](#passing-a-setting-or-a-secret) they get from the host (yours) |
| `.devcontainer/`, `compose.yaml` | the dev image and this checkout's compose project |
| `.github/` | CI (`core.yml` and one caller per layer), rulesets, repository settings |
| `tools/dev.py` | the host bootstrap (`make` on the host calls it) |
| `REPO.md`, `*/PURPOSE.md` | the self-describing docs and their generated index |
| `docs/`, `data/`, `logs/` | your docs (bar `docs/template/`), local data, session output |

## Targets

The composites run the core's part and then every layer's: each layer's make file adds its own to
them, so the same command works in every repo.

| Target | Does |
| --- | --- |
| `make setup` | every layer's dependencies and the git hooks (the devcontainer runs it) |
| `make check` | the gate: everything CI checks |
| `make lint`, `make test`, `make fix` | each part of the gate, or the autofixes, over every layer |
| `make audit`, `make upgrade` | known vulnerabilities; dependency upgrades inside the cooldown |
| `make run` | any other command, in the devcontainer ([below](#running-a-command-of-your-own)) |
| `make up`, `make down`, `make clean`, `make urls` | this checkout's containers, and the dev servers' addresses (`make up` first: `urls` starts nothing) |
| `make update`, `make drift`, `make regenerate` | take a template release; are we behind; re-apply the answers |
| `make add-stack`, `make remove-stack` | add or remove a layer (`STACK=python`) |
| `make template-why`, `make friction` | whose is this file; report a template problem |
| `make docs-index` | refresh REPO.md's index and required-checks table |
| `make repo-check`, `make repo-apply` | compare or apply `.github/`'s repository settings |

Run `make fix` before `make check`. The gate's hooks are the commit's, and some of them fix what they
find (Ruff, trailing whitespace; Prettier only reports). A hook that fixes a file fails the run,
which stops there and names the file: look at the change, then run it again. A commit does the same
(prek says `files were modified by this hook`): `git add` the fixed files and commit again. A push
or CI fails too, and there the fix goes in a new commit.

In every layer the template owns, `make lint`, and so `make check`, takes every file git doesn't
ignore, the ones you have not added yet too: no `git add` first. It never writes to git's index. A
hook that changes a new file fails and names it. In a layer of your own, lint with
`python3 make/prek_lint.py <directory>/`; `prek run --all-files` there takes tracked files only, and `make lint` warns while the layer has new
ones. Files that only your own global gitignore covers count as new, since the devcontainer
doesn't see it: list them in `.gitignore`. Two checks look at staged files only, so for a new file
they first run at the commit: its size, and gitleaks' search for secrets. The git hooks take the
files being committed or pushed. A hook that reads the whole tree (typos, the import rules, the type
checkers) sees new files as well.

A push runs every step of a commit again on the files being pushed, and each layer's type checker,
which a commit leaves out. The report is on stderr; look in it for `Failed`, since steps that passed
can follow. `make check` runs the same checks.

The first `make` with a new dev image pin needs the network: `tools/dev.py` checks that the pinned
devkit-core commit is its release tag's, and stops if it isn't. It remembers a proven pin in
`~/.cache/template-core/devkit-verified`, for every checkout on the machine. `make down` and
`make clean` always work.

### Running a command of your own

`make run ARGS="python -c 'print(1)'"` runs a command line in the devcontainer, from the repo's root,
on the host and in the devcontainer alike. Its stdin, stdout and stderr are the command's, and so is
your terminal if there is one.

- **Scratch scripts go in `logs/`**: git ignores it, so the hooks and the layers' linters, type
  checkers and coverage leave it alone. `make run ARGS="python logs/bench.py"`.
- **Python:** `python` and every tool of the stack are its venv's, and the package is importable.
- **Web:** a tool is `make run ARGS="pnpm --dir web exec tsc --version"`. Node looks for packages from
  the script's own directory, so hand a script in `logs/` to it on stdin, in `web/`:
  `make run ARGS="cd web && node --input-type=module < ../logs/x.mjs"` (`module-typescript` for a
  `.ts`).
- **Quoting:** your shell reads the line first, and takes `ARGS="..."` as it would any argument. The
  devcontainer's bash then reads what is in ARGS, once: pipes, `&&`, quotes and `$` work there, and
  make changes nothing. So in `ARGS='echo "$HOME"'` it is the devcontainer's `$HOME`, in
  `ARGS="echo $HOME"` the host's. It is one line; put more in a script. As in every recipe, an unset
  variable or a failure anywhere in a pipe fails the command (`bash -euo pipefail`).
- **Exit status:** 0 if the command succeeded. make itself exits with 2 for any failure, and prints the
  command's own status first (`Error 3`).

A `run` target of your own in `project.mk` replaces it.

### Passing a setting or a secret

On the host, a target that runs in the devcontainer sees nothing of your shell's environment, bar git's
own variables in a hook. A variable you set for it is dropped without a word: `make` can't tell which
of your shell's were meant. What does get there is declared in `project.mk`, outside its `ifeq`, and
arrives as an environment variable.

**A setting:** add its name to `FORWARD_ENV`.

```make
FORWARD_ENV += E2E_PORT EXAMPLE_TOKENS
```

Then `E2E_PORT=4173 make <target>` works, and so does `make <target> E2E_PORT=4173`. The first arrives
exactly as you set it, also when it is empty, has several lines or is JSON; in the second make reads a
`$`, so write it `$$`. A name that isn't set stays unset. In a makefile, give a default with
`E2E_PORT ?= 3000`, since `:=` wins over the environment. The names that the devcontainer sets itself
(`PATH`, `HOME`, `IN_DEVCONTAINER`, ...) are refused; others that change how tools run, such as
`NODE_OPTIONS`, are yours to name. The variables of the template's own targets (`ARGS`, `NAME`,
`VERSION`, ...) are always passed on, so they don't go in the list.

**A secret:** name it, say where 1Password keeps it (in its app: Copy Secret Reference), and say which
target needs it.

```make
SECRET_EXAMPLE_API_KEY := op://<vault>/<item>/<field>
SECRETS_FOR_sync := EXAMPLE_API_KEY
```

`make sync` on the host then asks 1Password's CLI (`op`) for it, which may ask you, and the target has
`EXAMPLE_API_KEY` in its environment for that run. No other target gets it or makes 1Password ask. The
reference is committed: if its names say too much, 1Password takes their IDs as well. It needs the ID
for a name with anything but letters, digits, `-`, `_`, `.` and spaces, and make would change a `$` or a
`#`. A target that runs `sync` needs a line of its own (`SECRETS_FOR_all := $(SECRETS_FOR_sync)`).

- **It isn't written anywhere:** not to a file, `.env`, an argument, `docker inspect` or make's output.
  While the target runs, every process it starts has it, and other processes of the same user in the
  devcontainer, root and whoever controls Docker can read it there.
- **Let the program read it from its environment.** `--key=$(EXAMPLE_API_KEY)` in a recipe puts
  it in the output and the process list, and `make -p`, `env` or `set -x` in a recipe print it.
- **Never** put the value in `project.mk`, in `FORWARD_ENV` (arguments, which `ps` shows), in `.env` or
  on make's command line (your shell's history).
- **CI** doesn't ask 1Password, and the template's own jobs pass on none of yours: keep a target that
  needs a secret out of `make check`. In a workflow of your own, give the job's secret to
  workflows-python's `devcontainer-run` action, as a `NAME=value` line in its `env`.
- **A variable that is already set** on the host is used instead of 1Password's, and `make` says so.
- **When it can't be had,** the target doesn't start, and `make` says why: no `op`, not signed in, a
  wrong reference, an empty field, no answer within a minute, `IS_HEADLESS_HOOK=1` (it can't wait for
  you), or a `make` typed inside the devcontainer, which has no `op`.

### An end-to-end check of your own

A check that a pull request has to pass, beside the template's own, is a target in `project.mk` that
`SMOKE_CHECKS` names:

```make
SMOKE_CHECKS += e2e

ifeq ($(IN_DEVCONTAINER),1)
.PHONY: e2e
e2e: ## the end-to-end tests
	python3 tools/e2e.py
endif
```

It then runs in a CI job that is already required, and in the same `make` target on the host. In a repo
with a python app that is `make smoke`, after the app's own check (beside it with `make -j`). Any other
repo has no smoke job, so it runs in `make check-core`, and so in `make check`. If it fails, the job
fails. It runs beside the template's own check, not instead of it, and a name that isn't a target is an
error. The template's jobs pass on no secrets.

### Stopping a command

Ctrl-C, `kill`, `timeout` or a closed terminal ends a `make <target>` on the host and what it runs in
the devcontainer, with everything that started: a server's reloader and workers, a test run's
workers. They get the same signal, have 10 seconds to end, and are then killed; `make` returns after
that. Other commands in the same devcontainer aren't touched. A git hook works the same way, so a
commit or push you interrupt is refused and its checks stop.

`kill -9` can't be noticed, so it leaves the command running in the devcontainer. A program that both
detaches itself and clears its environment isn't found either. When Docker doesn't answer, or a
process can't be ended (one of root's, say), `make` says so. `make down` stops what is left.

### `IS_HEADLESS_HOOK=1`: fail instead of waiting

On the host, `make` starts the devcontainer when it isn't running, and builds its image when that is
missing or out of date, which can take minutes. A caller that can't wait, such as a Claude Code hook,
sets `IS_HEADLESS_HOOK=1` in the environment. Every target that runs in the devcontainer, and
`make up`, then fails within a few seconds unless the devcontainer is up and current. It builds,
pulls, creates and starts nothing, a stopped container included, and prints one line with the reason
and the command for you to run (usually `make up`). When the devcontainer is ready, the target runs
as always, however long it takes, so give the hook a timeout too. `make bootstrap`, which sets a new
repo up, isn't covered: it can write before it stops.

The git hooks are gates: with the variable set and no devcontainer ready, a commit or push is
refused, never let through unchecked. A push that only deletes branches or tags has nothing to
check, so it goes through, as it does without the variable.

The template ships no Claude Code hook that formats before a commit: git's pre-commit hook already
runs the formatters, on what is being committed. If you want one for yourself, put this in
`.claude/settings.local.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "if": "Bash(git commit *)",
            "command": "IS_HEADLESS_HOOK=1 make -C \"$CLAUDE_PROJECT_DIR\" fix >&2 || true",
            "timeout": 60
          }
        ]
      }
    ]
  }
}
```

Keep the `|| true`: a failed `make` exits with 2, which tells Claude Code to block the call. It
changes files on disk, not what is already staged.

`make` alone lists every target, each layer's included. [lifecycles.md](lifecycles.md) maps each
lifecycle to its target and skill.
