# Contributing to Soil Whisperer

Thank you for your interest in improving **Soil Whisperer**.

## Getting Started

1. Fork this repository and clone your fork locally.
2. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # Linux/macOS:
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. Generate starter datasets and train ML models:
   ```bash
   python scripts/generate_datasets.py
   python scripts/train_models.py
   ```
4. Create a feature branch:
   ```bash
   git checkout -b feature/your-feature-name
   ```

## Standards

- Keep secrets, `.env`, local SQLite DBs, and generated `.joblib` files out of Git.
- Follow existing Flask blueprint and service-layer separation.
- Validate all user inputs and protect state-changing routes with `@login_required` and CSRF tokens.
- Never fabricate ML evaluation metrics or present demonstration data as real sensor/lab data.
- Add or update tests under `tests/` and verify:
  ```bash
  pytest -v
  ```

## Submitting a Pull Request

- Describe what changed, why, and how it was tested.
- Keep pull requests focused on a single feature or bug fix.
