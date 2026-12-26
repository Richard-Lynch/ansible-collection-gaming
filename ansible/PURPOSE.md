---
# managed by template-core
name: ansible
purpose: The ansible stack - an Ansible collection, its checks, its make targets and its release to Galaxy.
owner: template
committed: true
contents: [galaxy.yml, roles/, plugins/, tests/, collection.py, stack.mk, pyproject.toml]
---

# ansible

The ansible layer of template-core: one Ansible collection. Who owns what here:

- **template (owned, updated by `make update`):** `stack.mk`, `collection.py` (what the make targets
  run), `pyproject.toml` (3-way merged: add your own tools to its `dev` group), `.gitignore`.
- **seeded (yours from the first commit):** `galaxy.yml` (the collection's identity, **version** and
  dependencies), `meta/runtime.yml`, `.ansible-lint`, `README.md`, `CHANGELOG.md`, and the example
  role, filter and unit test under `roles/`, `plugins/` and `tests/`.
- **project:** every other role, plugin and test, and anything you add.

`uv.lock` is created by `make setup` and committed, like `python/uv.lock`.
