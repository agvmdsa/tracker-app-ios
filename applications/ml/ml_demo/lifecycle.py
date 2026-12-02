"""Owned broker-consumer readiness lifecycle."""


def clear_ready(path):
    path.unlink(missing_ok=True)
