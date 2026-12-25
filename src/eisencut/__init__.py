import os
__version__ = "0.4.0"
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")          # numpy reserves working memory for every thread it might use, and the sums here are small
