import os
from dotenv import load_dotenv

load_dotenv()

IBM_API_KEY = os.getenv("IBM_API_KEY", "FnrMnSyPAzOx2Y3-SNtvV_NG5oWAqn8Ed2_0twbkqII9")
IBM_PROJECT_ID = os.getenv("IBM_PROJECT_ID", "eb56b99d-2986-4025-905d-3ea065ab3186")
IBM_URL = os.getenv("IBM_URL", "https://us-south.ml.cloud.ibm.com")
MODEL_ID = os.getenv("MODEL_ID", "ibm/granite-4-h-small")
