"""核验层：溯源闸门 + 参考文献存在性核验。"""
from .citations import verify_citations  # noqa: F401
from .traceability import check_traceability  # noqa: F401

__all__ = ["check_traceability", "verify_citations"]
