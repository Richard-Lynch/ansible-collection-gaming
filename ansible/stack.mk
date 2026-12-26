# managed by template-core: the ansible stack's targets. The root Makefile includes every */stack.mk;
# this one feeds the aggregates (`make setup`, `check`, `test`, `upgrade`). `make lint` stays the
# offline hooks: ansible-lint needs the collection's dependencies from Galaxy, so it is in the gate.
# Stack-internal targets are `ansible-*`; `ansible-check` is CI's ansible job.
# The collection is the directory with galaxy.yml: ansible/. A collection that still keeps
# galaxy.yml at the repo's root says so in project.mk: `ANSIBLE_COLLECTION := .`
ANSIBLE_COLLECTION ?= ansible
# The ansible-core versions `ansible-sanity` and `ansible-test` run on: one. A move to another adds
# it here for as long as the move takes (docs/template/ansible.md, "Moving to another ansible-core").
ANSIBLE_CORE_VERSIONS ?= 2.21
# The Pythons of the hosts a collection's modules run on, besides the devcontainer's own: Debian 12
# (3.11), Ubuntu 24.04 (3.12), Debian 13 (3.13). The compile and import sanity tests and the unit
# tests run on each (docs/template/ansible.md, "The Pythons of the managed hosts").
ANSIBLE_PYTHONS ?= 3.11 3.12 3.13
ifeq ($(IN_DEVCONTAINER),1)
# Its own venv: /opt/venv is the python stack's.
ANSIBLE_UV := UV_PROJECT_ENVIRONMENT=/tmp/ansible-venv uv --directory ansible
ANSIBLE_RUN = $(ANSIBLE_UV) run python collection.py $(abspath $(ANSIBLE_COLLECTION))
# The same on each ansible-core of the list, laid over the locked tools: $(call ANSIBLE_RUN_ON,<action>)
ANSIBLE_RUN_ON = $(if $(strip $(ANSIBLE_CORE_VERSIONS)),,$(error ANSIBLE_CORE_VERSIONS is empty: nothing would be tested))set -e; for core in $(ANSIBLE_CORE_VERSIONS); do \
	$(ANSIBLE_UV) run --with "ansible-core==$$core.*" python collection.py $(abspath $(ANSIBLE_COLLECTION)) $(1) $(if $(strip $(ANSIBLE_PYTHONS)),--pythons $(ANSIBLE_PYTHONS),$(error ANSIBLE_PYTHONS is empty: the managed hosts' Pythons would not be tested)); done
STACK_SETUP += ansible-setup
STACK_CHECK += ansible-check
STACK_CHECK_CORE += ansible-disclose
STACK_TEST += ansible-test
STACK_UPGRADE += ansible-upgrade

.PHONY: ansible-setup ansible-check ansible-lint ansible-sanity ansible-test ansible-build
.PHONY: ansible-gates ansible-disclose
.PHONY: ansible-upgrade ansible-add ansible-release-status ansible-release-notes

ansible-setup: ## ansible: install its tools (creates/refreshes ansible/uv.lock; CI's UV_LOCKED=1 fails a stale one)
	$(ANSIBLE_UV) sync --all-groups

ansible-check: ansible-lint ansible-gates ansible-sanity ansible-test ansible-build ansible-release-notes ## ansible: the stack's gate (CI's ansible job)

ansible-lint: ## ansible: ansible-lint over the collection (.ansible-lint is yours)
	$(ANSIBLE_RUN) lint

ansible-gates: ## ansible: ansible-devkit's static checks of roles, plugins and molecule scenarios (devkit.toml is yours)
	$(ANSIBLE_RUN) gates

ansible-sanity: ## ansible: ansible-test sanity on each of ANSIBLE_CORE_VERSIONS, compile and import on ANSIBLE_PYTHONS too (tests/sanity/ignore-*.txt are yours)
	@$(call ANSIBLE_RUN_ON,sanity)

ansible-test: ## ansible: ansible-test units over tests/unit on each of ANSIBLE_CORE_VERSIONS and ANSIBLE_PYTHONS (nothing to run without it)
	@$(call ANSIBLE_RUN_ON,units)

ansible-disclose: ## ansible: the disclosure gate over what this branch adds to main (in the core's gate: it reads commits)
	$(ANSIBLE_RUN) disclose

ansible-build: ## ansible: the Galaxy tarball and its sha256 into ansible/dist/
	$(ANSIBLE_RUN) build

# What ansible-release.yml asks: both print to stdout only (`make -s`). A repo that also releases
# another module passes its own tag prefix, so the two never share a tag.
ANSIBLE_TAG_PREFIX ?= v
ansible-release-status: ## ansible: galaxy.yml's identity and version, the release tag, and whether that release exists (needs GH_TOKEN, GITHUB_REPOSITORY)
	@python3 ansible/collection.py $(abspath $(ANSIBLE_COLLECTION)) status --tag-prefix $(ANSIBLE_TAG_PREFIX)

ansible-release-notes: ## ansible: the CHANGELOG.md section of galaxy.yml's version (in the gate: a version without one fails before it is merged)
	@python3 ansible/collection.py $(abspath $(ANSIBLE_COLLECTION)) notes

ansible-upgrade: ## ansible: upgrade its tools inside the cooldown
	$(ANSIBLE_UV) lock --upgrade

ansible-add: ## ansible: add a tool inside the cooldown: ARGS="--dev molecule"
	$(if $(ARGS),,$(error ARGS is required, e.g. make ansible-add ARGS="--dev molecule"))
	$(ANSIBLE_UV) add $(ARGS)
endif
