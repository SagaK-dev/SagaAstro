"""Non-destructive recovery command: python -m sagaastro.recover BACKUP NEW_DB."""
import argparse
from .exchange import recover_to_new_database

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup")
    parser.add_argument("new_db")
    args = parser.parse_args()
    try:
        result = recover_to_new_database(args.backup, args.new_db)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Recovery failed: {error}\n")
    print(result)

if __name__ == "__main__":
    main()
