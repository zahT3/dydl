.PHONY: test lint dev install uninstall build clean skill-install docs-check ci

PY ?= python3
LANG ?= en

test:
	$(PY) -m unittest discover -s tests -v

lint:
	$(PY) -m py_compile src/dydl/*.py
	@$(PY) -c "import sys; sys.path.insert(0,'src'); import dydl.cli, dydl.i18n; print('import ok')"

dev:
	uv venv -q .venv && uv pip install -q -e '.[dev]'

install:
	uv tool install --force .

uninstall:
	uv tool uninstall dydl || true

build:
	rm -rf dist
	uv build

ci: lint test

clean:
	rm -rf dist build .venv src/*.egg-info
	find . -name __pycache__ -type d -exec rm -rf {} +
	rm -rf downloads .dydl-index.json

# Install the agent skill into every known agent skills directory.
#   make skill-install            # English (default)
#   make skill-install LANG=zh    # Chinese
skill-install:
	@lang="$(or $(SKILL_LANG),$(LANG))"; \
	case "$$lang" in zh*) src=skill/SKILL.zh-CN.md;; *) src=skill/SKILL.md;; esac; \
	for d in "$$HOME/.claude/skills" "$$HOME/.codex/skills" "$$HOME/.gemini/skills" "$$HOME/.cursor/skills" "$$HOME/.agents/skills"; do \
		mkdir -p "$$d/douyin-dl"; \
		cp "$$src" "$$d/douyin-dl/SKILL.md"; \
		echo "  ✓ $$d/douyin-dl/SKILL.md <- $$src"; \
	done

docs-check:
	$(PY) scripts/check_docs.py
