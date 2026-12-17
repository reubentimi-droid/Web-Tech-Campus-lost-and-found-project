# Entry point for AWS Elastic Beanstalk (it looks for "application" in application.py).
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend"))

from main import app as application  # noqa: E402

if __name__ == "__main__":
    application.run()
