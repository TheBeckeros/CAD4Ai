"""Strojtab FULL: complete tables from Leinveber/Vávra (all columns, provenance, fixes). See ../README.md."""
from ._core import NotInTable  # noqa: F401
from . import circlips, keys, edges, shafts, threads, bearings, defaults, bolting, fasteners, bearings2, seals, pins, drives  # noqa: F401

AREAS = {
    "hridel": ["edges", "circlips", "keys", "shafts", "threads", "bearings"],
}
