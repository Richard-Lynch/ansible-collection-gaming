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
  | `make ansible-sanity` | `ansible-test sanity` on each ansible-core it tests, and its compile and import tests on the managed hosts' Pythons (your `tests/sanity/ignore-*.txt` apply) |
  | `make ansible-test` | `ansible-test units` over `tests/unit/` on each of them and on those Pythons; nothing without it |
  | `make ansible-build` | `ansible-galaxy collection build` into `ansible/dist/`, with its sha256 |
  | `make ansible-release-notes` | `CHANGELOG.md` has the section of `galaxy.yml`'s version |

- ansible-test only works inside `ansible_collections/<namespace>/<name>/`, so each target runs on
  a copy of the files git knows (tracked, and new files it does not ignore) under
  `/tmp/ansible-workspace`, with the collections `galaxy.yml` depends on installed beside it from
  Galaxy. A file `.gitignore` lists is not checked and not built. `make ansible-build` takes tracked
  files only: `git add` a new role to build it, and a stray local file never reaches the tarball.
- The checks run on the devcontainer's Python, and what runs on a managed host on that host's too
  (below). ansible-lint, the gates and the build use the locked
  tools; sanity and the unit tests run on the ansible-core versions of `ANSIBLE_CORE_VERSIONS`, each
  laid over the locked tools at its newest patch release (inside the cooldown, not in `uv.lock`).

- ansible-test skips a sanity test whose program is not installed, with only a warning. Here that
  fails `make ansible-sanity`. The devcontainer has `shellcheck`, for your `*.sh` files; it has no
  PowerShell, which a `*.ps1` file needs.

## The Pythons of the managed hosts

A module runs on the managed host's Python, which is older than the devcontainer's. `ANSIBLE_PYTHONS`
in `ansible/stack.mk` lists them: 3.11 (Debian 12), 3.12 (Ubuntu 24.04) and 3.13 (Debian 13). On each,
`make ansible-sanity` runs ansible-test's `compile` and `import` tests and `make ansible-test` runs
the unit tests. On one that ansible-core's controller does not support (3.11), ansible-test runs only the
tests in `tests/unit/plugins/modules/` and `tests/unit/plugins/module_utils/`, whatever the others test: put
your modules' tests there. `make ansible-test` fails when a collection with modules has unit tests and all
are beside `tests/unit/plugins/`. The other sanity tests give the same answer on every Python and run once.
uv installs the interpreters when a check first needs them.

If your collection manages a host with another Python, set the whole list in `project.mk`
(`ANSIBLE_PYTHONS := 3.9 3.11 3.12 3.13`). ansible-test refuses a version its ansible-core does not support.
A `python_requires` in your `tests/config.yml` narrows all of this: `controller` leaves the older ones out.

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
- The required check `disclosure gate` (`ansible-disclose.yml`) is the same gate again, as `main` has
  it: the workflow, the scanner, its lock and the exemptions all come from `main`, and the PR's commits
  are only read. So a PR that edits any of them is still judged by the old ones. It holds against a fork
  and against an edit in the PR, not against someone with write access who means to get past it: a workflow
  of theirs, on any branch, can report a check of the same name.
- **The first time a repo gets that workflow**, GitHub cannot run it before it is on `main`. Merge that
  PR first and run `make repo-apply` after it, not before. A PR that was open by then needs a new
  commit, or an edit of its title, for the check to run.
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
3. If not, it builds the tarball in the devcontainer. A tag and a Galaxy version can't be taken back, so
   it then checks Galaxy and the key, creates the tag, and only then publishes to Galaxy, checks that
   Galaxy serves exactly that tarball, and creates the GitHub release with it. If GitHub refuses the
   tag, nothing is published.

The tag is `v<version>`; in a repo that also releases a python library, `ansible-v<version>`, so
each module has its own version, tag and release.

**Publishing is off until you turn it on.** Until then the run stops after the build and keeps
the tarball as the run's `collection` artifact. To turn it on:

1. `make repo-apply` (it creates the `release` environment, deployable from main only).
2. Put the Galaxy API token of the namespace's owner in 1Password, then set it as the `release`
   environment's secret `GALAXY_API_KEY`.
3. Only if a ruleset restricts who creates the release tag: let a GitHub App that is installed on the
   repo with `contents: write` bypass that rule, and give the `release` environment the App's id as the
   variable `RELEASE_APP_ID` and its private key as the secret `RELEASE_APP_PRIVATE_KEY`. Without them the
   workflow's own token creates the tag.
4. Set the repo's Actions variable `GALAXY_PUBLISH` to `true`.

The publishing job is the only one that reads the secrets, and it runs no code from the repo.
The check before the tag shows that Galaxy knows the key, not that the key may publish to the
namespace: if the upload is refused for that, replace the key and re-run.

After a failure, use **Re-run failed jobs** on that run: a version Galaxy already has is not
uploaded twice, and the run still holds the tarball it built. A new build of the same version has
another sha256 (the build is not reproducible), so a fresh run stops at "Galaxy serves ..., this
run built ..." rather than release a tarball Galaxy does not serve. A later commit can't finish the
version either: its tag is at the first one. If the first run's artifact is gone, release the next
patch version.

## Who may create a release tag, and other rules of your own

- **Only the release App (and admins) may create release tags:** `make update ARGS="-d release_app_id=<id>"`
  with the App's id writes `.github/rulesets/release-tag-creation.json`. The App belongs to the repo's owner:
  an organisation's repo needs the organisation's App, here and as `RELEASE_APP_ID` above. Beside a
  python library the rule covers the collection's `ansible-v*` tags alone: `release.yml` creates the library's.
- **The repo's admins may bypass the rulesets:** `-d admin_bypass=true` adds the admin role to the
  `bypass_actors` of each. Off, as in a new repo, nobody may.
- `make repo-apply` stops, with nothing changed, when GitHub has a ruleset that no file in `.github/rulesets/`
  declares. Declare it in a file there, `bypass_actors` included, or delete it by name:
  `make repo-apply ARGS="--delete-ruleset main-protection"` prints its JSON first, to put it back from. One
  whose name is declared is overwritten with the file: `make repo-check` shows the difference first.
- **A repo whose old rules require checks that are going away:** merge the stack beside the old workflows
  first. Then, on main, `make repo-apply` with `--delete-ruleset` for each old ruleset that the template's
  replace (`main`, `ci-ansible`, `version-tags`). Then remove the old workflows in a second PR. At no point is
  main without its required checks, and no PR waits for one that never reports.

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

## Renovate rules of your own

`renovate.json5` is the template's: never edit it. Rules of your own go in a `renovate.json` at the
repo's root, which the template never writes. Renovate reads only the first config file it finds, and
`renovate.json` comes before `renovate.json5`, so yours extends the template's by the repo's own name:

```json
{
  "$schema": "https://docs.renovatebot.com/renovate-schema.json",
  "extends": ["github><owner>/<repo>:renovate.json5"],
  "packageRules": [
    {
      "description": "No update of a package merges itself unless a rule below says so.",
      "matchPackageNames": ["/.*/"],
      "automerge": false
    },
    {
      "description": "GitHub's own actions: a patch at least 5 days old merges itself on green checks.",
      "matchManagers": ["github-actions"],
      "matchPackageNames": ["actions/**"],
      "matchUpdateTypes": ["patch"],
      "minimumReleaseAge": "5 days",
      "automerge": true
    }
  ]
}
```

- Your `packageRules` come after the shared preset's and the template's, and a later rule wins, so
  yours win over both. The two above are an example: write what your repo needs.
- **Adding the file to a repo that Renovate already runs on?** Renovate can remember which config
  file it used, and go on with `renovate.json5` for as long as that exists. After the merge, look at
  "Repository config" in the next job's log: until its `fileName` is `renovate.json`, your rules are
  not in force. A repo whose `renovate.json` Renovate already used is not affected.
- Keep the `extends` line. Without it nothing of the template's applies: Renovate opens PRs against
  template-owned files, and template releases stop arriving.
- Leave `ignorePaths` out: a list of yours replaces the template's instead of adding to it.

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
