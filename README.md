# 🚀 TCG Pregrading

[![Python](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![CI](https://github.com/ninadk10/tcg-pregrading/actions/workflows/ci.yml/badge.svg)](https://github.com/ninadk10/tcg-pregrading/actions/workflows/ci.yml)
[![Code style: ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![codecov](https://codecov.io/gh/ninadk10/tcg-pregrading/branch/main/graph/badge.svg)](https://codecov.io/gh/ninadk10/tcg-pregrading)

> **One-line description of what this project does.**

---

## 📋 Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Getting Started](#getting-started)
- [Usage](#usage)
- [Development](#development)
- [Testing](#testing)
- [Docker](#docker)
- [Contributing](#contributing)
- [License](#license)

---

## Overview

A longer description of the project. What problem does it solve? Who is it for?

### Key Features

- Feature 1
- Feature 2
- Feature 3

---

## Architecture

See [`docs/architecture/`](docs/architecture/) for detailed diagrams.

```
src/
└── tcg_pregrading/
    ├── __init__.py
    ├── core/           # Core business logic
    ├── models/         # Data models / schemas
    ├── utils/          # Shared utilities
    └── config.py       # Configuration management
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- Docker (optional)

### Installation

**Option 1: Local development**

```bash
# Clone the repo
git clone https://github.com/ninadk10/tcg-pregrading.git
cd tcg-pregrading

# Create virtual environment and install dependencies
make install
```

**Option 2: Docker**

```bash
docker compose up
```

### Environment Variables

Copy `.env.example` to `.env` and fill in the values:

```bash
cp .env.example .env
```

| Variable | Description | Default |
|----------|-------------|---------|
| `ENV` | Environment name | `development` |
| `LOG_LEVEL` | Logging verbosity | `INFO` |

---

## Usage

```python
from tcg_pregrading import YourClass

# Example usage
obj = YourClass(config="value")
result = obj.run()
```

---

## Development

```bash
make install      # Install all dependencies (including dev)
make lint         # Run ruff linter + formatter check
make format       # Auto-format code with ruff
make typecheck    # Run mypy type checking
make test         # Run all tests
make coverage     # Run tests with coverage report
make diagram      # Regenerate architecture diagrams
make clean        # Remove build artifacts
```

### Project Structure

```
.
├── src/tcg_pregrading/       # Source code
├── tests/
│   ├── unit/               # Unit tests
│   └── integration/        # Integration tests
├── notebooks/              # Jupyter notebooks (exploratory)
├── docs/
│   ├── architecture/       # Architecture diagrams
│   └── api/                # API documentation
├── docker/                 # Docker configs
├── scripts/                # Utility scripts
├── .github/workflows/      # CI/CD pipelines
├── pyproject.toml          # Project config & dependencies
├── Makefile                # Dev shortcuts
└── .env.example            # Environment variable template
```

---

## Testing

```bash
make test           # Run full test suite
make coverage       # With HTML coverage report → htmlcov/index.html
pytest tests/unit   # Unit tests only
pytest -k "test_name"  # Run specific test
```

---

## Docker

```bash
# Development
docker compose up

# Production build
docker build -f docker/Dockerfile.prod -t tcg_pregrading .

# Run container
docker run --env-file .env tcg_pregrading
```

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for full guidelines.

Quick start:

1. Fork the repo
2. Create a feature branch: `git checkout -b feat/your-feature`
3. Make changes and add tests
4. Run `make lint && make test`
5. Open a Pull Request

---

## License

MIT License — see [LICENSE](LICENSE).
