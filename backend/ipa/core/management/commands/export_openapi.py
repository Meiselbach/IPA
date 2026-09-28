"""Write the OpenAPI document used to generate the TypeScript client (frontend/src/api)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Export the OpenAPI schema as JSON"

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--output", default="../frontend/openapi.json")

    def handle(self, *args: Any, **options: Any) -> None:
        from ipa.api import api

        schema = api.get_openapi_schema(path_prefix="/api/v1")
        output = Path(options["output"])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        self.stdout.write(f"OpenAPI schema written to {output}")
