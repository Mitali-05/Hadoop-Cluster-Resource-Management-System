# tests/conftest.py
import sys
import os

# Add backend to Python path for unit tests
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../backend"))
