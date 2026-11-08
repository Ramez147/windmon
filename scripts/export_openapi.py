"""Print the backend's OpenAPI schema; committed as dashboard/openapi/openapi.json.

The frontend types are generated from that file, and CI fails if it is out of date.
"""

import json

from app.api.main import create_app

print(json.dumps(create_app().openapi(), indent=2, ensure_ascii=False))
