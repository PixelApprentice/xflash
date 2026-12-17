"""Hardware collector adapters for native OS and bootable environments."""
import platform
from .base import Collector, CommandResult, safe_exec
from .inventory import UnsupportedCollector
from .macos import MacOSCollector
from .linux import LinuxCollector
from .windows import WindowsCollector


def get_collector() -> Collector:
    """Return the appropriate hardware collector for the running OS."""
    adapters = {"Windows": WindowsCollector, "Linux": LinuxCollector, "Darwin": MacOSCollector}
    return adapters.get(platform.system(), UnsupportedCollector)()


__all__ = ["Collector", "CommandResult", "safe_exec", "LinuxCollector", "WindowsCollector", "MacOSCollector", "UnsupportedCollector", "get_collector"]
