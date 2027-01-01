"""Compatibility entry point: prefer python -m ops_atlas for new usage."""
from ops_atlas.cli import main
from ops_atlas.paths import PROJECT_ROOT as ROOT
from ops_atlas.retrieval import build, retrieve, evaluate, tokens
from ops_atlas.rag import ask

if __name__ == "__main__":
    main()
