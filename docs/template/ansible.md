# The ansible stack (template-core)

<!-- managed by template-core: updated with the template; put your own notes elsewhere in docs/. -->

How the ansible stack (`ansible/`: one Ansible collection) is checked, built and released.

## Running it

- The collection is `ansible/`: `galaxy.yml` (its namespace, name, **version** and dependencies),
  `meta/runtime.yml`, `roles/`, `plugins/`, `tests/unit/`. All of it is yours.
- `make setup` installs the tools (ansible-core, ansible-lint, ansible-devkit) from `ansible/uv.lock` into their
  own venv (commit the lock, like `python/uv.lock`). `make ansible-add ARGS="--dev <tool>"` adds
  one; `make ansible-upgrade` moves them inside the cooldown.
- `make ansible-check` (part of `make check`, and CI's one ansible job) is:

  | Target | What runs |
  | --- | --- |
  | `make ansible-lint` | ansible-lint with your `.ansible-lint` |
  | `make ansible-gates` | ansible-devkit's static checks of roles, plugins and molecule scenarios (below) |
  | `make ansible-sanity` | `ansible-test sanity` on each ansible-core it tests (your `tests/sanity/ignore-*.txt` apply) |
  | `make ansible-test` | `ansible-test units` over `tests/unit/` on each of them; nothing without it |
  | `make ansible-build` | `ansible-galaxy collection build` into `ansible/dist/`, with its sha256 |
  | `make ansible-release-notes` | `CHANGELOG.md` has the section of `galaxy.yml`'s version |

- ansible-test only works inside `ansible_collections/<namespace>/<name>/`, so each target runs on
  a copy of the files git knows (tracked, and new files it does not ignore) under
  `/tmp/ansible-workspace`, with the collections `galaxy.yml` depends on installed beside it from
  Galaxy. A file `.gitignore` lists is not checked and not built.
- The checks run on the devcontainer's Python. ansible-lint, the gates and the build use the locked
  tools; sanity and the unit tests run on the ansible-core versions of `ANSIBLE_CORE_VERSIONS`, each
  laid over the locked tools at its newest patch release (inside the cooldown, not in `uv.lock`).

## The static gates and the disclosure gate

Both are ansible-devkit's, at the release `ansible/uv.lock` pins; no workflow of its is called.

- `make ansible-gates` runs its checks of Ansible content: guards that cannot fire
  (`silent-guards`), a rendered credential that `--diff` would print (`diff-leak`), a molecule
  `verify.yml` that never runs (`molecule-verify`), undeclared or unpinned dependencies
  (`dependencies`), and `inventory-strict`, `rootfs-seal`, `vendored-secrets`,
  `agent-tree-writes`, `no-tracked-ignored`, `defaults-resolved`, `regex-anchors`. A finding names
  its rule; the rules are in ansible-devkit's `docs/RULES.md`. They need no configuration. A
  collection with more to tell them (a directory on a target that an agent can write, the script
  that selects molecule scenarios, a baseline of dependency findings) says so in a `devkit.toml`
  beside `galaxy.yml`, which then replaces the defaults in `ansible/collection.py` (`DEVKIT_TOML`).
  Each check is run by name, so a `[checks] skip` list in that file is not read.
- `make ansible-disclose` is part of `make check-core` (CI's core job, which has every commit). It
  reads what the branch adds to `main`, commit messages and authors included, and fails on a
  private address, a device's MAC, an email address outside the reserved example names, a SteamID
  or an `op://` reference with a real vault's name. Write examples with the reserved ones:
  `192.0.2.10`, `user@example.com`, `op://<vault>/<item>/<field>`. A fixture that has to break a
  rule is exempted in `.disclose-allow` at the repo's root (`<rule> <path glob> <reason>`), which
  is read as `main` has it: the exemption merges in its own PR first.
- The gate reads each new commit's author and committer too. A GitHub noreply address
  (`<id>+<login>@users.noreply.github.com`) passes; any other real address fails every PR, so set
  `git config user.email` to your noreply address before the first commit.

## Moving to another ansible-core

`ANSIBLE_CORE_VERSIONS` in `ansible/stack.mk` is the list sanity and the unit tests run on. It
holds one version: the one the collection's callers run. To move to the next, expand and contract:

1. **Expand.** Add the new version beside the old in `project.mk`, one line:
   `ANSIBLE_CORE_VERSIONS := 2.21 2.22`. Sanity and the unit tests now run on both, in the same
   required job.
2. Fix what the new version finds; move the callers to it.
3. **Contract.** When no caller runs the old version, drop it: `ANSIBLE_CORE_VERSIONS := 2.22`.
   Delete the line once the template's own default is that version.

## Releasing

A release is a merged change to `version` in `galaxy.yml`:

1. In one PR, change `version` and add its `## [x.y.z]` section to `CHANGELOG.md` (the release's
   notes; the release fails without it).
2. On the push to main, `ansible-release.yml` asks whether the tag of that version has a GitHub
   release. If it has, nothing happens: an unchanged version is never published again.
3. If not, it builds the tarball in the devcontainer, publishes it to Galaxy, checks that Galaxy
   serves exactly that tarball, then creates the tag and the GitHub release with the tarball.

The tag is `v<version>`; in a repo that also releases a python library, `ansible-v<version>`, so
each module has its own version, tag and release.

**Publishing is off until you turn it on.** Until then the run stops after the build and keeps
the tarball as the run's `collection` artifact. To turn it on:

1. `make repo-apply` (it creates the `galaxy` environment, deployable from main only).
2. Put the Galaxy API token of the namespace's owner in 1Password, then set it as the `galaxy`
   environment's secret `GALAXY_API_KEY`.
3. Set the repo's Actions variable `GALAXY_PUBLISH` to `true`.

The publishing job is the only one that reads the secret, and it runs no code from the repo.
After a failure, use **Re-run failed jobs** on that run: a version Galaxy already has is not
uploaded twice, and the run still holds the tarball it built. A new build of the same version has
another sha256 (the build is not reproducible), so a fresh run stops at "Galaxy serves ..., this
run built ..." rather than release a tarball Galaxy does not serve; if the first run's artifact is
gone, release the next patch version.

## A collection with galaxy.yml at the repo's root

A collection that predates this stack keeps `galaxy.yml`, `roles/` and `plugins/` at the root. It
takes the stack as it is and says where the collection is, in `project.mk`:

```make
ANSIBLE_COLLECTION := .
```

Then delete the example collection (`ansible/galaxy.yml`, `meta/`, `roles/`, `plugins/`, `tests/`,
`README.md`, `CHANGELOG.md`, `.ansible-lint`: seeds, never written again). Give each of the
collection's top-level directories (`meta/`, `plugins/`, `roles/`, `tests/`) a `PURPOSE.md`, which
`make lint` asks of every one (`docs/PURPOSE.md` shows the form), keep those out of the tarball with
`"*/PURPOSE.md"` in `build_ignore`, and run `make docs-index`. The template's own files at the root
(`ansible/`, `make/`, `tools/`, `docs/template/`, `.github/`, `.devcontainer/`, `Makefile`, `project.mk`, ...)
are never checked or built as the collection's: `.ansible-lint` and `build_ignore` need not name
them.

## Rules for agents

- Change the version only to release, and always with its `CHANGELOG.md` section.
- Roles declare their arguments in `meta/argument_specs.yml`; modules and plugins carry their
  documentation, which `make ansible-sanity` checks.
- A sanity failure is fixed, or ignored in `tests/sanity/ignore-<ansible-core version>.txt` with
  the reason as a comment.
- Dependencies on other collections are ranges in `galaxy.yml` (`">=1.0.0,<2.0.0"`), never a
  `requirements.yml` only CI reads. Renovate widens a range when a release falls outside it.
- A gate's finding is fixed in the role. A `devkit.toml` holds facts about the collection, not
  switches; `.disclose-allow` is for a fixture that cannot be written with a reserved example.
