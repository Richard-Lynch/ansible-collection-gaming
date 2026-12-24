# This project's own make targets (seeded by template-core; yours to change). Document each with
# `## ` so `make help` lists it. Keep recipes to single tool or script invocations (logic goes in
# tools/ or a stack's code). The root Makefile includes this file on the host and in the
# devcontainer, before the bridge:
# - most targets go inside the `ifeq` below: on the host, the bridge re-runs them in the devcontainer;
# - a target that must run on the host (it needs your git or gh credentials, or Docker as you) goes
#   outside it, listed in HOST_TARGETS.
#
# HOST_TARGETS += release
# .PHONY: release
# release: ## host: tag and push a release: VERSION=v1.2.3
# 	python3 tools/dev.py dk release tag $(VERSION)

# What targets in the devcontainer get from the host, as environment variables (nothing else reaches
# them; docs/template/core.md, "Passing a setting or a secret"). A secret is named by where 1Password
# keeps it, never by its value:
# FORWARD_ENV += E2E_PORT
# SECRET_API_KEY := op://<vault>/<item>/<field>
# SECRETS_FOR_seed := API_KEY

# A check of your own that a PR has to pass in CI, beside the template's (docs/template/core.md, "An
# end-to-end check of your own"):
# SMOKE_CHECKS += e2e

ifeq ($(IN_DEVCONTAINER),1)
# .PHONY: seed
# seed: ## load example data
# 	uv --directory python run python -m mypackage.seed
endif

# This collection keeps galaxy.yml, roles/ and plugins/ at the repo's root (its ansible-devkit
# layout), so the ansible stack's targets (ansible/layer.mk) check and build the root.
ANSIBLE_COLLECTION := .
