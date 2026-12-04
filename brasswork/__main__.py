"""Allows: python -m brasswork --input data --output output [--offline]"""
import sys

from .cli import main

sys.exit(main())
