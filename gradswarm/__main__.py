"""支持 ``python3 -m gradswarm`` 直接调用 CLI。"""
import sys

from gradswarm.cli import main

if __name__ == "__main__":
    sys.exit(main())
