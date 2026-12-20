"""Forecast and multi-city board cache backed by Amazon DynamoDB with local TTL fallback."""

from __future__ import annotations

import json
import os
import time
from typing import Any

try:
    import boto3
except ImportError:
    boto3 = None


class ForecastCache:
    """TTL-aware forecast + live India board cache using DynamoDB or local memory."""

    def __init__(self, table_name: str | None = None, ttl_seconds: int = 1800) -> None:
        self.table_name = (table_name or os.environ.get("DYNAMODB_TABLE", "")).strip()
        self.ttl_seconds = ttl_seconds
        self._memory: dict[str, dict[str, Any]] = {}
        self._table = None

        if self.table_name and boto3 is not None:
            self._table = boto3.resource("dynamodb").Table(self.table_name)

    @property
    def backend_name(self) -> str:
        return f"dynamodb:{self.table_name}" if self._table is not None else "local-memory"

    @staticmethod
    def build_key(latitude: float, longitude: float) -> str:
        return f"coord#{round(float(latitude), 2):.2f}_{round(float(longitude), 2):.2f}"

    def get(self, cache_key: str) -> dict[str, Any] | None:
        now_epoch = int(time.time())
        if self._table is not None:
            resp = self._table.get_item(Key={"pk": cache_key})
            item = resp.get("Item")
            if not item or int(item.get("ttl", 0)) <= now_epoch:
                return None
            payload = json.loads(item["payloadJson"])
            stored_epoch = int(item.get("storedEpoch", now_epoch))
        else:
            entry = self._memory.get(cache_key)
            if not entry or entry["ttl"] <= now_epoch:
                self._memory.pop(cache_key, None)
                return None
            payload = json.loads(entry["payloadJson"])
            stored_epoch = int(entry["storedEpoch"])

        age_seconds = max(0, now_epoch - stored_epoch)
        payload["cache"] = {
            "hit": True,
            "ageSeconds": age_seconds,
            "ttlSeconds": self.ttl_seconds,
            "backend": self.backend_name,
            "cacheKey": cache_key,
        }
        return payload

    def put(self, cache_key: str, payload: dict[str, Any]) -> dict[str, Any]:
        now_epoch = int(time.time())
        ttl_epoch = now_epoch + self.ttl_seconds
        stored_copy = json.loads(json.dumps(payload))
        stored_copy["cache"] = {
            "hit": False,
            "ageSeconds": 0,
            "ttlSeconds": self.ttl_seconds,
            "backend": self.backend_name,
            "cacheKey": cache_key,
        }

        verdict = stored_copy.get("verdict") or {}
        best_window = verdict.get("bestWindow") or {}
        location = stored_copy.get("location") or {}
        serialized = json.dumps(stored_copy)

        if self._table is not None:
            self._table.put_item(
                Item={
                    "pk": cache_key,
                    "cityName": location.get("name", ""),
                    "verdictCode": verdict.get("code", ""),
                    "bestWindowLabel": best_window.get("label", "none"),
                    "fetchedAt": stored_copy.get("fetchedAt", ""),
                    "storedEpoch": now_epoch,
                    "ttl": ttl_epoch,
                    "payloadJson": serialized,
                }
            )
        else:
            self._memory[cache_key] = {
                "storedEpoch": now_epoch,
                "ttl": ttl_epoch,
                "payloadJson": serialized,
            }
        return stored_copy

    def get_board(self, board_key: str = "board#india") -> dict[str, Any] | None:
        return self.get(board_key)

    def put_board(self, board_payload: dict[str, Any], board_key: str = "board#india") -> dict[str, Any]:
        now_epoch = int(time.time())
        ttl_epoch = now_epoch + max(self.ttl_seconds, 3600)
        stored_copy = json.loads(json.dumps(board_payload))
        stored_copy["cache"] = {
            "hit": False,
            "ageSeconds": 0,
            "ttlSeconds": max(self.ttl_seconds, 3600),
            "backend": self.backend_name,
            "cacheKey": board_key,
        }
        serialized = json.dumps(stored_copy)

        if self._table is not None:
            self._table.put_item(
                Item={
                    "pk": board_key,
                    "cityName": "India-12-City-Board",
                    "verdictCode": "board",
                    "bestWindowLabel": f"{len(stored_copy.get('cities', []))} cities",
                    "fetchedAt": stored_copy.get("updatedAt", ""),
                    "storedEpoch": now_epoch,
                    "ttl": ttl_epoch,
                    "payloadJson": serialized,
                }
            )
        else:
            self._memory[board_key] = {
                "storedEpoch": now_epoch,
                "ttl": ttl_epoch,
                "payloadJson": serialized,
            }
        return stored_copy
