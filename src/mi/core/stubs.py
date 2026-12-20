"""Marker for parts that exist in the structure but have not been designed or approved yet."""


class NotDesignedError(NotImplementedError):
    """Raised by every stub. The message points to the RESEARCH TODO of the module."""


def not_designed(where: str, what: str) -> NotDesignedError:
    return NotDesignedError(f"[{where}] not designed yet: {what}. See RESEARCH TODO in this module.")
