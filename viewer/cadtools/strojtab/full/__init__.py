"""Strojtab FULL: complete tables from Leinveber/Vávra (all columns, provenance, fixes). See ../README.md."""
from ._core import NotInTable  # noqa: F401
from . import circlips, keys, edges, shafts, threads, bearings, defaults, bolting, fasteners, bearings2, seals, pins, drives, profiles, threads2, fasteners2, pins2, drives2, gears, springs  # noqa: F401

AREAS = {
    "hridel": ["edges", "circlips", "keys", "shafts", "threads", "bearings"],
}
