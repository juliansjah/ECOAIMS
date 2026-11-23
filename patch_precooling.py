import sys
import re

file_path = "/Users/juliansyah/Documents/UNDIP/Disertasi/4. Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_FE v-2/ecoaims_frontend/services/precooling_api.py"
with open(file_path, "r") as f:
    content = f.read()

new_func = """def get_zones() -> Dict[str, Any]:
    data, err = _safe_get("/api/precooling/zones", timeout_s=5.0)
    data, err2 = _validate_contract("/api/precooling/zones", "precooling_zones_contract", data)
    if err or err2:
        return {"zones": [{"zone_id": "office_a", "name": "Office A", "type": "office"}], "count": 1, "error": err or err2}
    return data or {"zones": [{"zone_id": "office_a", "name": "Office A", "type": "office"}], "count": 1}"""

old_func = """def get_zones() -> Dict[str, Any]:
    data, err = _safe_get("/api/precooling/zones", timeout_s=5.0)
    data, err2 = _validate_contract("/api/precooling/zones", "precooling_zones_contract", data)
    if err or err2:
        return {"zones": [], "count": 0, "error": err or err2}
    return data or {"zones": [], "count": 0}"""

if old_func in content:
    content = content.replace(old_func, new_func)
    with open(file_path, "w") as f:
        f.write(content)
    print("Patched get_zones successfully")
else:
    print("Could not find get_zones")
