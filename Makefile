# managed by template-core: `make` lists targets; `make check` is the gate (D63).
# This file holds only the composites, the same in every repo. Every layer's targets are in its own
# make file: the core's in make/layer.mk, each stack's or service's in <layer>/layer.mk, and a port's
# binding, rendered only while that port is on, in <layer>/<port>.mk beside it. Each feeds the
# composites through the per-verb lists LAYER_SETUP, LAYER_LINT, LAYER_CHECK, LAYER_FIX, LAYER_TEST,
# LAYER_AUDIT and LAYER_UPGRADE (not LINT etc.: make predefines some of those). A layer's
# LAYER_CHECK entry is its whole gate (`<layer>-check`, the core's `check-core`), which its CI caller
# runs (.github/workflows/<layer>.yml); a check that needs the full history (the python library's
# changelog fragments) goes in LAYER_CHECK_CORE, which the core's job runs with every commit fetched.
# A layer with its own prek project adds it to LAYER_PREK (`python/`), and the core's hooks skip it.
# This project's own targets go in project.mk (seeded; yours), never here. The layers' files and
# project.mk come before the bridge, so a `HOST_TARGETS += x` in them reaches it; each keeps its
# devcontainer targets inside `ifeq ($(IN_DEVCONTAINER),1)`.
LAYER_MK := make/layer.mk $(filter-out make/layer.mk,$(sort $(wildcard */layer.mk)))
include $(LAYER_MK)
include $(filter-out $(LAYER_MK) make/%,$(sort $(wildcard $(addsuffix *.mk,$(dir $(LAYER_MK))))))
-include project.mk
include make/bridge.mk

ifeq ($(IN_DEVCONTAINER),1)
.PHONY: setup check check-core lint fix test audit upgrade

setup: $(LAYER_SETUP) ## install every layer's dependencies and the git hooks (postCreate)
	@:

check: $(LAYER_CHECK) ## the gate: everything CI checks (the core's and each layer's); `make fix` first: a file that needs formatting fails it
	@:

check-core: lint-core $(LAYER_CHECK_CORE) ## the core's gate (CI's core job, full history): its lint, the layers' history checks, then gitleaks over every commit
	gitleaks git --redact --no-banner

# This project's own end-to-end checks (`SMOKE_CHECKS += e2e` in project.mk) run in a required CI job:
# the app's smoke job (`make smoke`), after its own check, or the core's job in a repo without an app.
# make itself stops at a name without a rule, unless a file or directory has that name: that one is
# .PHONY, so that its recipe always runs, and a dry run first shows that there is one.
SMOKE_PATHS := $(wildcard $(SMOKE_CHECKS))
.PHONY: $(SMOKE_PATHS) $(SMOKE_PATHS:%=has-recipe-%)
$(if $(SMOKE_JOB),smoke,check-core): $(SMOKE_PATHS:%=has-recipe-%) $(SMOKE_CHECKS)
$(SMOKE_PATHS:%=has-recipe-%): has-recipe-%:
	@[ -n "$$($(MAKE) -sn $*)" ] || { echo "SMOKE_CHECKS names $*, a path here but no target with a recipe" >&2; exit 2; }

lint: $(LAYER_LINT) ## every prek hook over every file git doesn't ignore (each layer's too), then each layer's lint
	@:

fix: $(LAYER_FIX) ## format + autofix every layer
	@:

test: $(LAYER_TEST) ## every layer's tests; with ARGS, use one layer's own target (python-test, web-test)
	@:

audit: $(LAYER_AUDIT) ## known vulnerabilities in every layer's locked dependencies
	@:

# A recipe that runs the gate (or setup) clears ARGS: a command-line variable reaches every sub-make,
# so `make update ARGS="-d reseed=[python]"`'s copier arguments would become pytest's
# (https://github.com/Richard-Lynch/template-core/issues/189).
upgrade: $(LAYER_UPGRADE) ## upgrade every layer's dependencies inside the cooldown, then run the gate
	$(MAKE) check ARGS=
endif
