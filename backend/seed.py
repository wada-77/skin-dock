"""モック時系列をDBへ投入するCLI。

使い方:  python seed.py            （seed=42）
         python seed.py 7          （seed=7）
"""
import sys

from mock import seed_db

if __name__ == "__main__":
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 42
    n = seed_db(seed=seed)
    print(f"seeded {n} measurements (seed={seed})")
