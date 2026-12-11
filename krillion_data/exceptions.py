class KrillionDataError(Exception):
    """Base exception for all Krillion storage errors."""
    ...

class PathSecurityError(KrillionDataError):
    """Raised when an input fails validation or escapes the storage root."""
    ...

class ChallengeNotFoundError(KrillionDataError):
    """Raised when a requested date, question, or category file does not exist."""
    ...

class MalformedQuestionError(KrillionDataError):
    """Raised when a question file violates the expected Q:/A: format."""
    ...