import logging
import sys


# Writes one line per event to stderr with the time, level, component, thread and message
def configure_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        stream=sys.stderr,
        format="%(asctime)s.%(msecs)03d %(levelname)-4s [%(name)s] [%(threadName)s] %(message)s",
        datefmt="%H:%M:%S",
    )
