"""Opt-in local streaming entrypoint; base serving module remains unchanged."""
from src.integration.food_api import app
from .scan_event_ingestion import router

app.include_router(router)
