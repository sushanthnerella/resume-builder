"""AWS Lambda entry point for the API (API Gateway HTTP API → Mangum → FastAPI)."""
from mangum import Mangum

from .app import app

handler = Mangum(app, lifespan="off")
