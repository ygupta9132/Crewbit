import os
import sys

# The backend modules sit one level up and are imported as top-level names
# (main, vectorstore, hr_agent, sentiment), matching how uvicorn loads them.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
