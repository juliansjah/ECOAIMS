#!/bin/bash
# Start script for Phase-3 cache worker

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}Starting Phase-3 Cache Worker${NC}"
echo "========================================"

# Check if Redis is running
echo -n "Checking Redis connection... "
if redis-cli ping > /dev/null 2>&1; then
    echo -e "${GREEN}OK${NC}"
else
    echo -e "${RED}FAILED${NC}"
    echo -e "${YELLOW}Warning: Redis is not running. Starting Redis...${NC}"
    
    # Try to start Redis (macOS with Homebrew)
    if command -v brew > /dev/null 2>&1; then
        brew services start redis
        sleep 2
        
        if redis-cli ping > /dev/null 2>&1; then
            echo -e "${GREEN}Redis started successfully${NC}"
        else
            echo -e "${RED}Cannot start Redis. Please start Redis manually.${NC}"
            echo "Command: redis-server"
            exit 1
        fi
    else
        echo -e "${RED}Homebrew not found. Please start Redis manually.${NC}"
        exit 1
    fi
fi

# Check Python environment
echo -n "Checking Python environment... "
if command -v python3 > /dev/null 2>&1; then
    PYTHON_CMD="python3"
elif command -v python > /dev/null 2>&1; then
    PYTHON_CMD="python"
else
    echo -e "${RED}Python not found${NC}"
    exit 1
fi
echo -e "${GREEN}Using $PYTHON_CMD${NC}"

# Check Python version
PYTHON_VERSION=$($PYTHON_CMD -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo -e "Python version: ${GREEN}$PYTHON_VERSION${NC}"

# Check dependencies
echo -n "Checking dependencies... "
if $PYTHON_CMD -c "import redis, sqlalchemy, fastapi" > /dev/null 2>&1; then
    echo -e "${GREEN}OK${NC}"
else
    echo -e "${YELLOW}Missing dependencies${NC}"
    echo "Installing required packages..."
    pip install redis sqlalchemy fastapi
fi

# Set environment variables
export REDIS_URL="${REDIS_URL:-redis://localhost:6379}"
export REDIS_PREFIX="${REDIS_PREFIX:-ecoaims:indoor}"

echo ""
echo -e "${GREEN}Configuration:${NC}"
echo "  REDIS_URL: $REDIS_URL"
echo "  REDIS_PREFIX: $REDIS_PREFIX"
echo "  PYTHONPATH: $(pwd)"
echo ""

# Create logs directory
LOG_DIR=".run/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/cache_worker_$(date +%Y%m%d_%H%M%S).log"

echo -e "${GREEN}Starting cache worker...${NC}"
echo -e "Log file: ${YELLOW}$LOG_FILE${NC}"
echo "========================================"

# Run the cache worker
cd "$(dirname "$0")/.."
$PYTHON_CMD -m api.cache_worker 2>&1 | tee "$LOG_FILE"