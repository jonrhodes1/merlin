#!/bin/bash
# Double-click to open the 814 Flying Tigers viewer on http://localhost:8814
cd "$(dirname "$0")"
python3 tools/serve.py
