PYTHON ?= python3
PY := .venv/bin/python
PORT ?= 8000
ONLY ?=
ARGS ?=

ONLY_FLAG := $(if $(ONLY),--only $(ONLY))

.DEFAULT_GOAL := help
.PHONY: help setup venv update fetch build rematch rescan run publish

help:
	@echo "make setup            create .venv and install requirements"
	@echo "make venv             recreate .venv with $(PYTHON) and latest packages"
	@echo "make update           fetch fixtures and videos, match, build docs/"
	@echo "make fetch            fetch and match only, no build"
	@echo "make build            render docs/"
	@echo "make rematch          re-match stored videos (after editing teams.yaml) and build"
	@echo "make rescan           deep re-list channel uploads and build"
	@echo "make run              serve docs/ on http://localhost:$(PORT)"
	@echo "make publish          commit everything as 'Update' and push"
	@echo ""
	@echo "Options: ONLY=<sport|competition>  ARGS='<extra flags>'  PORT=<port>"

VENV_STAMP := .venv/.installed

$(VENV_STAMP): requirements.txt
	test -x $(PY) || $(PYTHON) -m venv .venv
	.venv/bin/pip install -r requirements.txt
	@touch $@

setup: $(VENV_STAMP)

venv:
	rm -rf .venv
	$(PYTHON) -m venv .venv
	$(PY) -m pip install -U -r requirements.txt
	@touch $(VENV_STAMP)
	@$(PY) --version

update: $(VENV_STAMP)
	$(PY) -m recaps all $(ONLY_FLAG) $(ARGS)

fetch: $(VENV_STAMP)
	$(PY) -m recaps update $(ONLY_FLAG) $(ARGS)

build: $(VENV_STAMP)
	$(PY) -m recaps build

rematch: $(VENV_STAMP)
	$(PY) -m recaps all --skip-youtube $(ONLY_FLAG) $(ARGS)

rescan: $(VENV_STAMP)
	$(PY) -m recaps all --full-rescan $(ONLY_FLAG) $(ARGS)

run:
	@echo "http://localhost:$(PORT)"
	python3 -m http.server -d docs $(PORT)

publish:
	git add -A
	git commit -m "Update"
	git push
