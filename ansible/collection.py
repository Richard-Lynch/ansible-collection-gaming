# managed by template-core
"""What the ansible stack's make targets run (ansible/stack.mk): `collection.py ROOT ACTION`.

ROOT is the collection's directory (the one with galaxy.yml). ansible-test only works inside
`ansible_collections/<namespace>/<name>/`, so `lint`, `sanity`, `units` and `build` run on a copy
of the files git knows (tracked, and new ones it does not ignore; `build` takes the tracked ones
only, so a local file never reaches Galaxy) at that path under WORKSPACE, with the collections
galaxy.yml depends on installed beside it from Galaxy. The template's own tooling is not the
collection's content and is left out of the copy: this stack's files, and beside a collection at
the repo's root everything else the template put there (TEMPLATE_PATHS).

- `lint`: ansible-lint.
- `sanity`: `ansible-test sanity` on this interpreter, in ansible-test's own venv. A test that it
  skips because the test's program is not installed fails: ansible-test itself only warns.
  Then its compile and import tests on each of `--pythons`, the managed hosts': what a module
  must do there is parse and import.
- `units`: `ansible-test units` the same way, on this interpreter and on each of `--pythons`;
  nothing to do without tests/unit. On a Python that ansible-core's controller does not support,
  ansible-test runs the tests of modules and module_utils only.
- `gates`: ansible-devkit's static checks of Ansible content (GATES), each over the same copy.
  What they need to know about the collection is its `devkit.toml`; without one, DEVKIT_TOML.
  Every gate runs; one finding fails.
- `disclose`: ansible-devkit's disclosure gate over the commits this branch, or the one that ends
  at `--commit`, adds to the default branch (on that branch, its last commit; every commit when there
  is none to compare with):
  private addresses, device MACs, email addresses and secret references have no place in a
  published collection's repo. Exemptions are read from `.disclose-allow` as the default branch
  has it, so a branch cannot widen its own.
- `build`: the Galaxy tarball in ansible/dist/, with its sha256 beside it.
- `status`: `namespace=`, `name=`, `version=`, `tag=` and `released=true|false` (a GitHub release
  of that tag exists; needs GH_TOKEN and GITHUB_REPOSITORY), one per line, for CI.
- `notes`: the CHANGELOG.md section of galaxy.yml's version, for the GitHub release.
"""

import argparse
import hashlib
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

WORKSPACE = Path(os.environ.get("ANSIBLE_WORKSPACE", "/tmp/ansible-workspace"))  # noqa: S108
# The managed hosts' Pythons, installed by uv beside the image's own, which its user cannot change.
PYTHONS = Path(os.environ.get("ANSIBLE_PYTHONS_DIR", "/tmp/ansible-pythons"))  # noqa: S108
STACK = Path(__file__).resolve().parent
# What a branch is compared with (the workflows run on main too). The full name: a tag called
# `origin/main` would win over the short one, and could make a gate read nothing.
DEFAULT_BRANCH = "refs/remotes/origin/main"
DIST = STACK / "dist"
OWN_FILES = {"collection.py", "stack.mk", "pyproject.toml", "uv.lock", "PURPOSE.md"}
# Beside a collection at the repo's root: what the template put there (a test in template-core
# holds the list to a rendered repo). README.md, .gitignore and docs/ of your own are the collection's.
TEMPLATE_PATHS = (
    ".claude", ".copier-answers.yml", ".devcontainer", ".editorconfig", ".gitattributes", ".githooks",
    ".github", ".hadolint.yaml", ".mcp.json", ".pre-commit-config.yaml", "AGENTS.md", "CLAUDE.md",
    "Makefile", "REPO.md", "_typos.toml", "compose.yaml", "data", "docs/PURPOSE.md", "docs/template",
    "logs", "make", "project.mk", "renovate.json5", "tools", "typos.base.toml", "zizmor.yml", STACK.name,
)  # fmt: skip
# ansible-devkit's checks of Ansible content. Its others are not run: runner-guards.yml
# runs workflow-fork-guard and lab-triggers, and the rest check an estate repo's rulebook, Home
# Assistant plays and hard-coded facts, which a collection has none of.
GATES = (
    "inventory-strict", "silent-guards", "rootfs-seal", "vendored-secrets", "agent-tree-writes",
    "molecule-verify", "no-tracked-ignored", "defaults-resolved", "regex-anchors", "dependencies",
    "diff-leak",
)  # fmt: skip
ON_TARGET = ("modules", "module_utils")  # what of plugins/ runs on the managed host
FIELD = r"^{key}:\s*[\"']?([^\"'\s#]+)[\"']?\s*(?:#.*)?$"
VERSION = re.compile(r"\d+\.\d+\.\d+")
# ansible-test's warning when it skips a sanity test for want of its program (it then exits 0)
NOT_INSTALLED = re.compile(r'Required program "([^"]+)" not found')


class CollectionError(Exception):
    """The action can't be carried out; the message says why."""


def field(galaxy: str, key: str) -> str:
    found = re.search(FIELD.format(key=key), galaxy, re.MULTILINE)
    if not found:
        msg = f"galaxy.yml has no top-level `{key}:`"
        raise CollectionError(msg)
    return found.group(1)


def identity(root: Path, *, release: bool = False) -> tuple[str, str, str]:
    """galaxy.yml's namespace, name and version; a release needs a plain MAJOR.MINOR.PATCH."""
    try:
        galaxy = (root / "galaxy.yml").read_text()
    except FileNotFoundError:
        msg = f"{root} has no galaxy.yml: it is not a collection's directory"
        raise CollectionError(msg) from None
    namespace, name, version = (field(galaxy, key) for key in ("namespace", "name", "version"))
    if release and not VERSION.fullmatch(version):
        msg = f"galaxy.yml's version is {version!r}: a release needs MAJOR.MINOR.PATCH"
        raise CollectionError(msg)
    return namespace, name, version


def dependencies(root: Path) -> list[str]:
    """galaxy.yml's `dependencies:` as `namespace.name:range` (a block mapping or `{}`)."""
    wanted, inside = [], False
    for line in (root / "galaxy.yml").read_text().splitlines():
        if re.match(r"^dependencies:", line):
            inside = True
        elif inside and (entry := re.match(r"^\s+[\"']?([\w.]+)[\"']?:\s*[\"']?([^\"'#]+)", line)):
            wanted.append(f"{entry.group(1)}:{entry.group(2).strip()}")
        elif inside and line.strip() and not line.lstrip().startswith("#"):
            inside = False
    return wanted


def run(*argv: str, cwd: Path, env: dict[str, str] | None = None) -> None:
    print("+", *argv, flush=True)
    done = subprocess.run(argv, cwd=cwd, env=os.environ | (env or {}), check=False)  # noqa: S603
    if done.returncode:
        msg = f"`{argv[0]}` failed (exit {done.returncode})"
        raise CollectionError(msg)


def run_every_test(*argv: str, cwd: Path, env: dict[str, str]) -> None:
    """`run` for ansible-test's sanity tests: one that was skipped for want of its program fails."""
    print("+", *argv, flush=True)
    missing: set[str] = set()
    with subprocess.Popen(  # noqa: S603
        argv, cwd=cwd, env=os.environ | env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, errors="replace",
    ) as process:  # fmt: skip
        for line in process.stdout or ():
            print(line, end="", flush=True)
            missing.update(NOT_INSTALLED.findall(line))
    if process.returncode:
        msg = f"`{argv[0]}` failed (exit {process.returncode})"
        raise CollectionError(msg)
    if missing:
        msg = f"{', '.join(sorted(missing))} not installed here, so ansible-test skipped a test of your files"
        raise CollectionError(msg)


# What the gates are told about a collection that has no devkit.toml of its own: where its Ansible
# and Python are, and that no directory on a target is an unprivileged agent's.
DEVKIT_TOML = """\
[paths]
ansible_roots = ["roles", "playbooks"]
vendored = ["tests/output/"]
[silent_guards]
own_collections = "<namespace>.<name>"
vendored_collections_dir = "collections.galaxy"
[regex_anchors]
paths = ["plugins", "tests"]
[agent_tree]
tree_roots = []
concat_roots = []
config_dir_aliases = {}
[molecule]
selector = "ci/affected-scenarios.sh"
"""


def template_owned(file: str, root: Path) -> bool:
    if root == STACK:
        return Path(file).parts[:1] in [(own,) for own in OWN_FILES]
    return any(file == path or file.startswith(f"{path}/") for path in TEMPLATE_PATHS)


def own_ignores(copy: Path, root: Path) -> None:
    """Keep only the collection's own files in the copy's tests/sanity/ignore-*.txt.

    While ansible-devkit's own workflow still runs sanity over the whole repo, those lists name the
    template's files too. They are not in the copy, and ansible-test fails an ignore of a file
    that does not exist.
    """
    for ignores in sorted((copy / "tests" / "sanity").glob("ignore-*.txt")):
        lines = ignores.read_text().splitlines(keepends=True)
        own = [line for line in lines if not (line.split() and template_owned(line.split()[0], root))]
        if own != lines:
            ignores.write_text("".join(own))


def workspace(root: Path, *, install: bool = True, new_files: bool = True) -> tuple[Path, dict[str, str]]:
    """A fresh copy of the collection where ansible-test accepts it, and its dependencies."""
    namespace, name, _version = identity(root)
    copy = WORKSPACE / "ansible_collections" / namespace / name
    shutil.rmtree(copy, ignore_errors=True)
    listed = subprocess.run(  # noqa: S603
        ["git", "ls-files", "-z", "--cached", *(["--others", "--exclude-standard"] if new_files else [])],  # noqa: S607
        cwd=root, capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    for file in filter(None, listed.split("\0")):
        source = root / file
        if template_owned(file, root):
            continue
        # a deleted file is still listed until it is staged; a link is copied as a link
        if source.is_symlink() or source.is_file():
            target = copy / file
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target, follow_symlinks=False)
    if not (copy / "galaxy.yml").is_file():
        msg = "git does not track galaxy.yml: `git add` the collection first (only tracked files are built)"
        raise CollectionError(msg)
    own_ignores(copy, root)
    env = {"ANSIBLE_COLLECTIONS_PATH": str(WORKSPACE)}
    if install and (wanted := dependencies(root)):
        run("ansible-galaxy", "collection", "install", "-p", str(WORKSPACE), *wanted, cwd=copy)
    return copy, env


def python() -> str:
    return f"{sys.version_info.major}.{sys.version_info.minor}"


def installed(pythons: list[str]) -> dict[str, str]:
    """The environment in which ansible-test finds ``pythons``, each installed by uv if it isn't."""
    if not pythons:
        return {}
    uv = {"UV_PYTHON_INSTALL_DIR": str(PYTHONS), "UV_PYTHON_PREFERENCE": "only-managed"}
    run("uv", "python", "install", "--no-bin", *pythons, cwd=STACK, env=uv)
    found = [os.environ["PATH"]]  # first: `python` stays this venv's
    for version in pythons:
        done = subprocess.run(  # noqa: S603
            ["uv", "python", "find", "--no-project", version],  # noqa: S607
            cwd=STACK, env=os.environ | uv, capture_output=True, text=True, check=False,
        )  # fmt: skip
        if done.returncode:
            msg = f"uv installed no Python {version}: {done.stderr.strip()}"
            raise CollectionError(msg)
        found.append(str(Path(done.stdout.strip()).parent))
    return {"PATH": os.pathsep.join(found)}


def on_ansible_core() -> None:
    """Say which ansible-core this run is on: `make ansible-sanity` runs once for each it tests."""
    print(f"ansible-core {importlib.metadata.version('ansible-core')}", flush=True)


def others(pythons: list[str]) -> list[str]:
    """``pythons`` without this interpreter's version, which is always tested."""
    return [version for version in pythons if version != python()]


def lint(root: Path) -> None:
    copy, env = workspace(root)
    run("ansible-lint", cwd=copy, env=env)


def sanity(root: Path, pythons: list[str]) -> None:
    on_ansible_core()
    copy, env = workspace(root)
    env |= installed(others(pythons))
    run_every_test("ansible-test", "sanity", "--venv", "--python", python(), "--color", cwd=copy, env=env)
    for version in others(pythons):
        run_every_test(
            "ansible-test", "sanity", "--venv", "--python", version, "--test", "compile", "--test", "import",
            "--color", cwd=copy, env=env,
        )  # fmt: skip


def refuse_unrun_tests(root: Path) -> None:
    """Fail when no unit test of the modules is where ansible-test looks for one.

    On a Python that only a managed host has, it runs the tests in ON_TARGET alone, by their path, and
    skips all others with a warning.
    """
    code = [f for name in ON_TARGET for f in (root / "plugins" / name).rglob("*.py")]
    tests = {f.relative_to(root / "tests" / "unit") for f in (root / "tests" / "unit").rglob("test_*.py")}
    placed = [test for test in tests if test.parts[0] == "plugins" and test.parts[1] in ON_TARGET]
    elsewhere = sorted(str(test) for test in tests if test.parts[0] != "plugins")
    if any(f.name != "__init__.py" for f in code) and elsewhere and not placed:
        msg = (
            "the collection has modules, and ansible-test would run none of its unit tests on a managed"
            " host's Python: it runs those in tests/unit/plugins/modules/ and"
            f" tests/unit/plugins/module_utils/ there. Move the modules' own: {', '.join(elsewhere)}"
        )
        raise CollectionError(msg)


def units(root: Path, pythons: list[str]) -> None:
    if not (root / "tests" / "unit").is_dir():
        print("no tests/unit: nothing to run")
        return
    refuse_unrun_tests(root)
    on_ansible_core()
    copy, env = workspace(root)
    env |= installed(others(pythons))
    for version in [python(), *others(pythons)]:
        run("ansible-test", "units", "--venv", "--python", version, "--color", cwd=copy, env=env)


def build(root: Path) -> None:
    namespace, name, version = identity(root, release=True)
    copy, env = workspace(root, new_files=False)
    shutil.rmtree(DIST, ignore_errors=True)
    run("ansible-galaxy", "collection", "build", "--output-path", str(DIST), cwd=copy, env=env)
    tarball = DIST / f"{namespace}-{name}-{version}.tar.gz"
    digest = hashlib.sha256(tarball.read_bytes()).hexdigest()
    (DIST / "sha256").write_text(f"{digest}  {tarball.name}\n")
    print(f"built {tarball} (sha256 {digest})")


def git(*argv: str, cwd: Path) -> str | None:
    """What git printed, or None when it said no."""
    done = subprocess.run(["git", *argv], cwd=cwd, capture_output=True, text=True, check=False)  # noqa: S603, S607
    return None if done.returncode else done.stdout.strip()


def own_baseline(copy: Path, root: Path) -> None:
    """Keep only the collection's own files in the copy's baseline of dependency findings.

    While ansible-devkit's own workflow still checks the whole repo, the baseline holds the
    template's files too. They are not in the copy, so here those entries would be stale.
    """
    try:
        settings = tomllib.loads((copy / "devkit.toml").read_text()).get("dependencies", {})
    except tomllib.TOMLDecodeError as error:
        msg = f"devkit.toml is not valid TOML: {error}"
        raise CollectionError(msg) from None
    baseline = copy / settings.get("baseline", "deps-baseline.json")
    if not baseline.is_file():
        return
    try:
        recorded = json.loads(baseline.read_text())
    except ValueError as error:
        msg = f"{baseline.name} is not valid JSON: {error}"
        raise CollectionError(msg) from None
    for section in ("entries", "reasons"):
        recorded[section] = {
            key: value
            for key, value in (recorded.get(section) or {}).items()
            if not template_owned(key.partition("|")[2].partition("|")[0], root)
        }
    baseline.write_text(json.dumps(recorded, indent=2) + "\n")


def gates(root: Path) -> None:
    copy, _env = workspace(root, install=False)
    if not (copy / "devkit.toml").is_file():
        namespace, name, _version = identity(root)
        (copy / "devkit.toml").write_text(DEVKIT_TOML.replace("<namespace>.<name>", f"{namespace}.{name}"))
    own_baseline(copy, root)
    # the checks ask git what is tracked: the copy is a repository of exactly the collection's files
    run("git", "init", "--quiet", cwd=copy)
    run("git", "add", "--all", "--force", cwd=copy)
    failed = []
    for gate in GATES:
        print("+ devkit check", gate, flush=True)
        done = subprocess.run(  # noqa: S603
            ["devkit", "check", gate], cwd=copy, env=os.environ | {"DEVKIT_ROOT": str(copy)}, check=False  # noqa: S607
        )
        if done.returncode:
            failed.append(gate)
    if failed:
        msg = f"{', '.join(failed)} failed (paths are from the collection's directory)"
        raise CollectionError(msg)


def disclose(_root: Path, commit: str = "HEAD") -> None:
    top = git("rev-parse", "--show-toplevel", cwd=STACK)
    head = git("rev-parse", "--verify", "--quiet", commit + "^{commit}", cwd=STACK)
    if not top or not head:
        msg = "git has no commit to read here (the disclosure gate reads commits, in a git repository)"
        raise CollectionError(msg)
    repo = Path(top)
    scope = ["--allow-missing", "secrets-cache", "--allow-missing", "trufflehog"]
    since = git("merge-base", head, DEFAULT_BRANCH, cwd=repo)
    allowed_at = DEFAULT_BRANCH  # as it is now, not where this branch left it
    if since == head:  # this is main itself: read the commit that was just merged
        since = allowed_at = git("rev-parse", "--verify", "--quiet", f"{head}^", cwd=repo)
    with tempfile.TemporaryDirectory() as scratch:
        if since:
            scope += ["--since", since]
            allow = git("show", f"{allowed_at}:.disclose-allow", cwd=repo)
            if allow is not None:
                (Path(scratch) / "allow").write_text(allow + "\n")
                scope += ["--allow", f"{scratch}/allow"]
        else:
            print(f"no {DEFAULT_BRANCH} to compare with: every commit is read, with no exemptions")
        run("devkit", "disclose", "--repo", str(repo), "--sha", head, *scope, cwd=repo)


def released(tag: str) -> bool:
    """Whether the GitHub release of ``tag`` exists.

    Raises:
        CollectionError: GitHub gave anything but a yes or a no.
    """
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GH_TOKEN")
    if not repo or not token:
        msg = "status needs GITHUB_REPOSITORY and GH_TOKEN (it asks GitHub for the release)"
        raise CollectionError(msg)
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    request = urllib.request.Request(  # noqa: S310
        f"{api}/repos/{repo}/releases/tags/{tag}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310
            json.load(answer)
    except urllib.error.HTTPError as error:
        if error.code == 404:  # noqa: PLR2004
            return False
        msg = f"GitHub answered {error.code} for the release {tag}"
        raise CollectionError(msg) from None
    return True


def status(root: Path, prefix: str) -> None:
    namespace, name, version = identity(root, release=True)
    tag = f"{prefix}{version}"
    facts = {"namespace": namespace, "name": name, "version": version, "tag": tag}
    facts["released"] = "true" if released(tag) else "false"
    print("\n".join(f"{key}={value}" for key, value in facts.items()))


def notes(root: Path) -> None:
    version = identity(root)[2]
    changelog = root / "CHANGELOG.md"
    text = changelog.read_text() if changelog.is_file() else ""
    section = re.search(
        rf"^## \[?v?{re.escape(version)}(?![\d.])\]?[^\n]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL
    )
    if not section or not section.group(1).strip():
        msg = f"CHANGELOG.md has no section for {version}: add `## [{version}]` with its notes"
        raise CollectionError(msg)
    print(section.group(1).strip())


ACTIONS = {
    "lint": lint, "gates": gates, "disclose": disclose, "build": build, "notes": notes,
}  # fmt: skip
ON_PYTHONS = {"sanity": sanity, "units": units}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", type=Path, help="the collection's directory (galaxy.yml's)")
    parser.add_argument("action", choices=[*ACTIONS, *ON_PYTHONS, "status"])
    parser.add_argument("--pythons", nargs="*", default=[], help="sanity, units: the managed hosts' Pythons")
    parser.add_argument("--tag-prefix", default="v", help="status: the release tag before the version")
    parser.add_argument("--commit", default="HEAD", help="disclose: the last commit to read")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        if args.action == "status":
            status(root, args.tag_prefix)
        elif args.action == "disclose":
            disclose(root, args.commit)
        elif args.action in ON_PYTHONS:
            ON_PYTHONS[args.action](root, args.pythons)
        else:
            ACTIONS[args.action](root)
    except CollectionError as error:
        print(f"collection.py {args.action}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
