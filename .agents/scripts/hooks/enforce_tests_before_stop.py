# Forwarder
from scripts.hooks.enforce_tests_before_stop import main
if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    main()
