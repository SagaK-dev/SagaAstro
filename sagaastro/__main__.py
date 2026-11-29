import argparse
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description="SagaAstro M0 configuration editor")
    parser.add_argument("--db", type=Path, default=Path.home()/".sagaastro"/"profiles.sqlite3")
    args = parser.parse_args()
    from .gui import run
    run(args.db)

if __name__ == "__main__":
    main()
