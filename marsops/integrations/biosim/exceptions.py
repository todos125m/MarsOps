class BioSimError(Exception):
    """Base error for simulator integration."""


class ProtocolError(BioSimError):
    """Malformed response or violated run invariant."""


class ScenarioError(BioSimError):
    """Invalid or unsupported XML."""


class TransportError(BioSimError):
    """Request failed before a usable response arrived."""


class UncertainWrite(BioSimError):
    """The server may have applied the command. Do not retry blindly."""


class ServerError(BioSimError):
    def __init__(self, status, message):
        self.status = status
        super().__init__(f"BioSim HTTP {status}: {message}")
