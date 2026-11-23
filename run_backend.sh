#!/bin/bash
# ECOAIMS Backend Startup Script
# Run backend on port 8050

echo "Starting ECOAIMS Backend..."
export FLASK_ENV=production
python3 -c "
from app import app
app.run(host='127.0.0.1', port=8050, debug=False)
" 2>&1