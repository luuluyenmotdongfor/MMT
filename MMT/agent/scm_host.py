"""Entry point used by SCM with the system Python and its isolated (-I) mode."""
from pathlib import Path
import site
import sys


def main():
    root = Path(__file__).resolve().parents[1]
    site.addsitedir(str(root / ".venv/Lib/site-packages"))
    sys.path.insert(0, str(root))
    import servicemanager
    from agent.service import OGKAgentService

    servicemanager.Initialize()
    servicemanager.PrepareToHostSingle(OGKAgentService)
    servicemanager.StartServiceCtrlDispatcher()


if __name__ == "__main__":
    main()
