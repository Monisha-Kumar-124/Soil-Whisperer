"""Agriculture features blueprint package."""

from flask import Blueprint

agriculture_bp = Blueprint("agriculture", __name__)

from app.agriculture import routes  # noqa: E402, F401
