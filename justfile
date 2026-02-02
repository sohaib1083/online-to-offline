_default:
  @just --list

# Static analysis
lint:
  uv run --frozen --extra dev ruff format --check
  uv run --frozen --extra dev ruff check
  uv pip install --dry-run -r env_requirements.txt

# Apply automatic fixes for linting
fix:
  uv run --frozen --extra dev ruff check --fix

# Formatting
fmt:
  uv run --frozen --extra dev ruff format

# Run tests for the environment
test:
  uv run --frozen --extra test pytest

check:
  uv run --frozen --extra dev pm_env check
