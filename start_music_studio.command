#!/bin/zsh
cd "$(dirname "$0")"
exec .venv/bin/python scripts/start_music_feature_preview.py --port 8770
