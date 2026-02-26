"""Entry point for running directly with Python."""
import os
import uvicorn

from api.config import get_settings

if __name__ == "__main__":
    settings = get_settings()
    # Railway (and other PaaS) inject PORT — take priority over API_PORT
    port = int(os.environ.get("PORT", settings.api_port))
    uvicorn.run(
        "api.app:app",
        host=settings.api_host,
        port=port,
        reload=False,
        log_level=settings.log_level.lower(),
    )
