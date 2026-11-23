from datetime import datetime, timezone
import logging
from typing import List, Dict

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from api.http_middleware import add_request_id_middleware

logger = logging.getLogger(__name__)

app = FastAPI(title="ECO-AIMS Help & FAQ API", version="1.0")
add_request_id_middleware(app, skip_paths={"/health"}, logger=logger)

class FAQItem(BaseModel):
    question: str
    answer: str
    category: str
    tags: List[str] = []

# FAQ Database
faq_data = [
    {
        "question": "How do I interpret the SOC values?",
        "answer": "SOC (State of Charge) shows the battery level as a percentage. Keep it between 15-85% for optimal battery health. Red alerts appear below 15%, orange above 85%.",
        "category": "Battery",
        "tags": ["battery", "soc", "health"]
    },
    {
        "question": "What do the alert colors mean?",
        "answer": "🔴 Red: Critical - Battery below 15% or system failure. 🟠 Orange: Warning - Battery above 85% or high grid cost. 🟡 Yellow: Caution - Renewable energy deficit. 🟢 Green: Normal - System operating optimally.",
        "category": "Alerts",
        "tags": ["alerts", "colors", "status"]
    },
    {
        "question": "How often is data updated?",
        "answer": "Real-time data updates every 2 seconds. Forecasts are generated hourly. Historical data can be viewed in daily, weekly, or monthly aggregations.",
        "category": "Data",
        "tags": ["update", "frequency", "real-time"]
    },
    {
        "question": "Can I export the data?",
        "answer": "Yes! Use the Reports tab to download data in CSV or JSON format. Reports include energy consumption, battery performance, and system efficiency metrics.",
        "category": "Reports",
        "tags": ["export", "download", "csv", "json"]
    },
    {
        "question": "What is the battery management strategy?",
        "answer": "The system uses a health-conscious approach: charge with renewable energy first (PV/Wind), maintain SOC between 15-85%, and prioritize battery over expensive grid power.",
        "category": "Battery",
        "tags": ["strategy", "health", "renewable"]
    },
    {
        "question": "How do I set up MQTT sensors?",
        "answer": "Configure your MQTT broker on port 1883 (non-TLS) or 8883 (TLS). Use topics: ecoaims/supply/pv, ecoaims/supply/wt, ecoaims/demand/hvac, etc. Payload format: {\"timestamp\": \"2024-01-01T12:00:00Z\", \"sensor_id\": \"pv_01\", \"value\": 2500}",
        "category": "Setup",
        "tags": ["mqtt", "sensors", "configuration"]
    },
    {
        "question": "What are the API endpoints?",
        "answer": "Main API: http://127.0.0.1:8008 - Data optimization, alerts, Precooling Engine, and Precooling Settings. BMS API: http://127.0.0.1:8009 - Battery management. Legacy Settings API: http://127.0.0.1:5000 - Configuration (optional). Reports API: http://127.0.0.1:8010 - Report generation.",
        "category": "API",
        "tags": ["api", "endpoints", "ports"]
    },
    {
        "question": "How do I run the tests?",
        "answer": "Run 'make test' to execute all unit tests. Run 'pytest tests/test_specific.py -v' for specific test files. Ensure all dependencies are installed first.",
        "category": "Development",
        "tags": ["testing", "pytest", "make"]
    },
    {
        "question": "What is the renewable energy priority?",
        "answer": "System prioritizes: 1) Solar PV, 2) Wind Turbine, 3) Battery storage, 4) Grid as backup. This minimizes grid dependency and maximizes renewable utilization.",
        "category": "Energy",
        "tags": ["renewable", "priority", "solar", "wind"]
    },
    {
        "question": "How do I interpret efficiency metrics?",
        "answer": "Self-Consumption Ratio (SCR): % of renewable energy used directly. Self-Sufficiency Ratio (SSR): % of demand met by renewables. Battery Efficiency: Charge/discharge round-trip efficiency. Grid Independence: % of time operating without grid import.",
        "category": "Metrics",
        "tags": ["efficiency", "metrics", "scr", "ssr"]
    }
]


@app.get("/health")
def health():
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat()}

class HelpRequest(BaseModel):
    query: str
    category: str = "all"

@app.get("/help/faq")
def get_faq(category: str = "all", search: str = ""):
    """Get FAQ items, optionally filtered by category or search term."""
    filtered = faq_data
    
    if category != "all":
        filtered = [item for item in filtered if item["category"].lower() == category.lower()]
    
    if search:
        search_lower = search.lower()
        filtered = [item for item in filtered 
                     if search_lower in item["question"].lower() or 
                        search_lower in item["answer"].lower() or
                        any(search_lower in tag.lower() for tag in item["tags"])]
    
    return {
        "faq": filtered,
        "count": len(filtered),
        "category": category,
        "search": search
    }

@app.get("/help/categories")
def get_categories():
    """Get all available FAQ categories."""
    categories = list(set(item["category"] for item in faq_data))
    return {"categories": sorted(categories)}

@app.post("/help/search")
def search_help(request: HelpRequest):
    """Search help content with natural language query."""
    query_lower = request.query.lower()
    
    # Simple keyword matching
    relevant_items = []
    for item in faq_data:
        score = 0
        
        # Question match
        if query_lower in item["question"].lower():
            score += 3
        
        # Answer match  
        if query_lower in item["answer"].lower():
            score += 2
        
        # Tag match
        if any(query_lower in tag.lower() for tag in item["tags"]):
            score += 1
        
        # Category match
        if request.category != "all" and item["category"].lower() == request.category.lower():
            score += 1
        
        if score > 0:
            relevant_items.append({**item, "relevance_score": score})
    
    # Sort by relevance
    relevant_items.sort(key=lambda x: x["relevance_score"], reverse=True)
    
    return {
        "results": relevant_items[:5],  # Top 5 most relevant
        "query": request.query,
        "category": request.category,
        "total_found": len(relevant_items)
    }

@app.get("/help/getting-started")
def getting_started():
    """Get getting started guide."""
    return {
        "guide": {
            "title": "Getting Started with ECO-AIMS",
            "steps": [
                {
                    "step": 1,
                    "title": "Start the Backend Services",
                    "description": "Run 'uvicorn api.qa_scorecard_fastapi:app --port 8008' and 'uvicorn api.bms_api:app --port 8009'",
                    "command": "uvicorn api.qa_scorecard_fastapi:app --port 8008"
                },
                {
                    "step": 2,
                    "title": "Launch the Dashboard", 
                    "description": "Start the canonical frontend (repo FE) and point it to the backend base_url",
                    "command": "make fe-run-canonical API_PORT=8008"
                },
                {
                    "step": 3,
                    "title": "Configure MQTT Sensors",
                    "description": "Set up your MQTT broker and configure sensors with topics like 'ecoaims/supply/pv'",
                    "config_example": {
                        "host": "localhost",
                        "port": 1883,
                        "topics": ["ecoaims/supply/pv", "ecoaims/supply/wt", "ecoaims/demand/hvac"]
                    }
                },
                {
                    "step": 4,
                    "title": "Monitor System Performance",
                    "description": "Use the dashboard tabs to monitor real-time data, forecasts, and battery status"
                },
                {
                    "step": 5,
                    "title": "Generate Reports",
                    "description": "Use the Reports tab or API endpoints to export energy data and analytics"
                }
            ]
        }
    }

@app.get("/help/troubleshooting")
def troubleshooting():
    """Get troubleshooting guide."""
    return {
        "troubleshooting": [
            {
                "issue": "Dashboard not loading",
                "solution": "Check if all backend services are running on correct ports (8008, 8009, 5000, 8010)"
            },
            {
                "issue": "No data from sensors",
                "solution": "Verify MQTT broker is running and sensor topics are correctly configured"
            },
            {
                "issue": "Battery alerts not working",
                "solution": "Check BMS API is running on port 8009 and battery parameters are within safe ranges"
            },
            {
                "issue": "Reports not generating",
                "solution": "Ensure Reports API is running on port 8010 and output directories exist"
            },
            {
                "issue": "Port conflicts",
                "solution": "Use 'lsof -i :PORT' to check port usage and stop conflicting processes"
            }
        ]
    }

@app.get("/help/api-reference")
def api_reference():
    """Get API reference documentation."""
    return {
        "apis": [
            {
                "name": "Main API",
                "port": 8008,
                "endpoints": [
                    {"method": "POST", "path": "/optimize", "description": "Optimize energy distribution"},
                    {"method": "POST", "path": "/dashboard/alerts/check", "description": "Check system alerts"},
                    {"method": "GET", "path": "/api/precooling/status", "description": "Precooling status"},
                    {"method": "POST", "path": "/api/precooling/simulate", "description": "Run precooling simulation"},
                    {"method": "GET", "path": "/api/precooling/settings", "description": "Get precooling settings"},
                    {"method": "POST", "path": "/api/precooling/settings/apply", "description": "Apply precooling settings"}
                ]
            },
            {
                "name": "BMS API", 
                "port": 8009,
                "endpoints": [
                    {"method": "POST", "path": "/bms/measurement", "description": "Update battery measurements"},
                    {"method": "POST", "path": "/bms/integrate-renewable", "description": "Integrate renewable energy"},
                    {"method": "GET", "path": "/bms/status", "description": "Get battery status"}
                ]
            },
            {
                "name": "Legacy Settings API",
                "port": 5000,
                "endpoints": [
                    {"method": "POST", "path": "/settings", "description": "Save system settings"},
                    {"method": "GET", "path": "/settings", "description": "Get current settings"}
                ]
            },
            {
                "name": "Reports API",
                "port": 8010,
                "endpoints": [
                    {"method": "POST", "path": "/reports/generate", "description": "Generate energy reports"},
                    {"method": "GET", "path": "/reports/list", "description": "List available reports"}
                ]
            }
        ]
    }
