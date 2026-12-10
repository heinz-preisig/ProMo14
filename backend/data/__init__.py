from fastapi import APIRouter

router = APIRouter()

# Registers the /data endpoints onto ``router``.
from . import service  # noqa: F401,E402
