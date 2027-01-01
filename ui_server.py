"""Compatibility launcher: python -m ops_atlas.web.server is also supported."""
from ops_atlas.web.server import main, serve

if __name__ == "__main__":
    main()
