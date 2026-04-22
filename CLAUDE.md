# tcg-pregrading

AI-powered pre-grading tool for One Piece TCG cards.

## Architecture
Three-layer hybrid pipeline:
1. CV Rules Layer — OpenCV centering, corner, edge detection
2. CNN Model Layer — EfficientNet fine-tuned on graded card images
3. LLM Ensemble Layer — GPT-4o, Claude, Gemini structured scoring
Final score via weighted meta-learner (Ridge/XGBoost)

## Stack
- Python 3.11, Poetry
- opencv-python, torch, torchvision, transformers
- httpx (async), requests, python-dotenv
- MLflow for experiment tracking
- Streamlit for local UI

## Project Structure
ingest/       # eBay scraping, PSA verification, image downloading
pipeline/     # CV rules, CNN model, LLM ensemble
data/         # raw/ and processed/ image folders, manifest.json
models/       # saved model weights
cache/        # temporary eBay API response cache

## Conventions
- Async (httpx) for all network calls
- All secrets via .env / os.getenv()
- Type hints throughout
- Private helpers prefixed with _
