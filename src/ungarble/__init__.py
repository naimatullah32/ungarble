"""Fix PDFs whose text copies, searches or extracts as garbage."""

from .repair import FontReport, Report, UngarbleError, check, fix

__all__ = ["FontReport", "Report", "UngarbleError", "check", "fix"]
__version__ = "0.1.0"
