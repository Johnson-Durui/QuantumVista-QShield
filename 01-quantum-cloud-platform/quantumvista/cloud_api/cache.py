"""
QuantumVista Cloud v3.0 — Pluggable Redis / In-Memory Compilation Cache & Token-Bucket Rate Limiter
====================================================================================================

面向高并发量子云平台的核心缓存与网关限流组件：
1. Compilation Cache (`CacheService`)：
   - 对高频重复提交的 `(backend_id, opt_level, compare_all, sha256(qasm))` 编译请求做 TTL 缓存，
     避免重复运行高开销的 SABRE 多次随机种子路由；
   - 配置 `QV_REDIS_URL` 时自动连接生产 Redis 集群，未配置或不可达时无缝降级为线程安全 LRU 内存缓存。
2. Token-Bucket Rate Limiter (`TokenBucketLimiter`)：
   - 按多租户 `tenant_id` 粒度执行令牌桶限流，防止单个用户刷爆后台量子仿真/编译资源池。
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, Optional, Tuple


class CacheService:
    """支持 Redis 生产集群与本地线程安全 LRU 降级的双模缓存服务."""

    def __init__(self, redis_url: Optional[str] = None, max_memory_items: int = 256) -> None:
        self._lock = threading.RLock()
        self._mem: "OrderedDict[str, Tuple[float, str]]" = OrderedDict()
        self._max_items = max_memory_items
        self._hits = 0
        self._misses = 0
        self._redis_client: Any = None
        self.backend_name = "memory-lru"

        if redis_url:
            try:
                import redis  # type: ignore[import-untyped]

                client = redis.Redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=1.0)
                client.ping()
                self._redis_client = client
                self.backend_name = "redis"
            except Exception:
                self._redis_client = None
                self.backend_name = "memory-lru (redis-fallback)"

    @staticmethod
    def build_compile_key(qasm: str, backend_id: str, opt_level: int, compare_all: bool) -> str:
        digest = hashlib.sha256(qasm.strip().encode("utf-8")).hexdigest()[:24]
        return f"qv:compile:{backend_id}:O{opt_level}:cmp{int(compare_all)}:{digest}"

    def get_json(self, key: str) -> Optional[Dict[str, Any]]:
        if self._redis_client is not None:
            try:
                raw = self._redis_client.get(key)
                if raw is not None:
                    self._hits += 1
                    return json.loads(raw)
                self._misses += 1
                return None
            except Exception:
                pass

        now = time.monotonic()
        with self._lock:
            item = self._mem.get(key)
            if item is None:
                self._misses += 1
                return None
            exp, raw = item
            if exp < now:
                del self._mem[key]
                self._misses += 1
                return None
            self._mem.move_to_end(key)
            self._hits += 1
            return json.loads(raw)

    def set_json(self, key: str, value: Dict[str, Any], ttl_sec: int = 300) -> None:
        raw = json.dumps(value, ensure_ascii=False)
        if self._redis_client is not None:
            try:
                self._redis_client.setex(key, ttl_sec, raw)
                return
            except Exception:
                pass

        exp = time.monotonic() + ttl_sec
        with self._lock:
            self._mem[key] = (exp, raw)
            self._mem.move_to_end(key)
            while len(self._mem) > self._max_items:
                self._mem.popitem(last=False)

    def metrics(self) -> Dict[str, Any]:
        total = self._hits + self._misses
        hit_rate = round(self._hits / total, 4) if total > 0 else 0.0
        return {
            "cache_backend": self.backend_name,
            "cache_hits": self._hits,
            "cache_misses": self._misses,
            "cache_hit_rate": hit_rate,
            "cached_entries": len(self._mem) if self._redis_client is None else -1,
        }


class TokenBucketLimiter:
    """线程安全的租户级令牌桶限流器."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[str, Tuple[float, float, int]] = {}  # tenant_id -> (tokens, last_ts, rpm)
        self._allowed_total = 0
        self._rejected_total = 0

    def allow(self, tenant_id: str, rpm: int = 120) -> Tuple[bool, int]:
        rate_per_sec = max(1.0, rpm / 60.0)
        capacity = float(max(10, rpm))
        now = time.monotonic()
        with self._lock:
            tokens, last_ts, _ = self._buckets.get(tenant_id, (capacity, now, rpm))
            tokens = min(capacity, tokens + (now - last_ts) * rate_per_sec)
            if tokens >= 1.0:
                tokens -= 1.0
                self._buckets[tenant_id] = (tokens, now, rpm)
                self._allowed_total += 1
                return True, int(tokens)
            self._buckets[tenant_id] = (tokens, now, rpm)
            self._rejected_total += 1
            return False, 0

    def stats(self) -> Dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            tenants = []
            for tenant_id, (tokens, last_ts, rpm) in sorted(self._buckets.items()):
                rate_per_sec = max(1.0, rpm / 60.0)
                capacity = float(max(10, rpm))
                refilled = min(capacity, tokens + (now - last_ts) * rate_per_sec)
                tenants.append(
                    {
                        "tenant_id": tenant_id,
                        "rpm_limit": rpm,
                        "tokens_remaining": round(refilled, 1),
                    }
                )
            return {
                "active_tenants_tracked": len(self._buckets),
                "active_buckets": len(self._buckets),
                "default_rpm": 600,
                "total_allowed": self._allowed_total,
                "total_rejected": self._rejected_total,
                "tenants": tenants,
            }
