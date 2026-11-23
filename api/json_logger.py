import logging
import json
import traceback
import sys
from datetime import datetime, timezone
import contextvars

# Context variables to hold request-scoped information
fe_session_var = contextvars.ContextVar("fe_session", default="")
request_id_var = contextvars.ContextVar("request_id", default="")

class JSONFormatter(logging.Formatter):
    def format(self, record):
        log_record = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Include context variables if they exist
        fe_session = fe_session_var.get()
        if fe_session:
            log_record["fe_session"] = fe_session
            
        request_id = request_id_var.get()
        if request_id:
            log_record["request_id"] = request_id

        if record.exc_info:
            log_record["exception"] = "".join(traceback.format_exception(*record.exc_info))

        return json.dumps(log_record)

def setup_json_logging():
    # Don't alter root logger handlers during pytest, otherwise caplog breaks
    import os
    if "PYTEST_CURRENT_TEST" in os.environ:
        root_logger = logging.getLogger()
        for handler in root_logger.handlers[:]:
            if isinstance(handler, logging.StreamHandler) and not isinstance(handler, logging.FileHandler):
                if getattr(handler, "stream", None) in {sys.stdout, sys.stderr, sys.__stdout__, sys.__stderr__}:
                    root_logger.removeHandler(handler)
        return
        
    # Set up root logger
    root_logger = logging.getLogger()
    
    # Remove existing stream handlers, keep others (like pytest or file handlers)
    for handler in root_logger.handlers[:]:
        if isinstance(handler, logging.StreamHandler) and not isinstance(handler, logging.FileHandler):
            root_logger.removeHandler(handler)
        
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter())
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)

    # Configure uvicorn loggers to use the same format
    for logger_name in ["uvicorn", "uvicorn.error", "uvicorn.access", "fastapi"]:
        logger = logging.getLogger(logger_name)
        logger.handlers = []
        logger.addHandler(handler)
        logger.propagate = False
