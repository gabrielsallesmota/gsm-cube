"""Armazenamento: Upstash Redis (Vercel) ou um arquivo local para testes.

Só usa operações simples (get/set/mget/incr/hash/set), todas disponíveis no Upstash pela API REST.
"""
import json
import os
import threading
import time


class LocalStore:
    """Imitação mínima do Redis guardada em memória (e opcionalmente num arquivo JSON)."""

    def __init__(self, path=None):
        self.path = path
        self.lock = threading.RLock()
        self.kv, self.exp = {}, {}
        if path and os.path.exists(path):
            try:
                data = json.load(open(path, encoding="utf-8"))
                self.kv = {k: (set(v["s"]) if isinstance(v, dict) and "s" in v else v) for k, v in data.items()}
            except Exception:
                pass

    def _save(self):
        if not self.path:
            return
        out = {k: ({"s": sorted(v)} if isinstance(v, set) else v) for k, v in self.kv.items()}
        tmp = self.path + ".tmp"
        json.dump(out, open(tmp, "w", encoding="utf-8"))
        os.replace(tmp, self.path)

    def _alive(self, k):
        e = self.exp.get(k)
        if e and e < time.time():
            self.kv.pop(k, None)
            self.exp.pop(k, None)
        return k in self.kv

    def get(self, k):
        with self.lock:
            return self.kv.get(k) if self._alive(k) else None

    def mget(self, *keys):
        with self.lock:
            return [self.kv.get(k) if self._alive(k) else None for k in keys]

    def set(self, k, v, ex=None):
        with self.lock:
            self.kv[k] = str(v)
            if ex:
                self.exp[k] = time.time() + ex
            else:
                self.exp.pop(k, None)
            self._save()

    def delete(self, *keys):
        with self.lock:
            for k in keys:
                self.kv.pop(k, None)
            self._save()

    def incr(self, k):
        with self.lock:
            v = int(self.kv.get(k) or 0) + 1
            self.kv[k] = str(v)
            self._save()
            return v

    def hset(self, k, field, value):
        with self.lock:
            self.kv.setdefault(k, {})[field] = str(value)
            self._save()

    def hget(self, k, field):
        with self.lock:
            return (self.kv.get(k) or {}).get(field)

    def hgetall(self, k):
        with self.lock:
            return dict(self.kv.get(k) or {})

    def hdel(self, k, *fields):
        with self.lock:
            h = self.kv.get(k) or {}
            for f in fields:
                h.pop(f, None)
            self._save()

    def sadd(self, k, *members):
        with self.lock:
            self.kv.setdefault(k, set()).update(members)
            self._save()

    def smembers(self, k):
        with self.lock:
            return set(self.kv.get(k) or set())


class RedisStore:
    def __init__(self, url, token):
        from upstash_redis import Redis
        self.r = Redis(url=url, token=token)

    def get(self, k):
        return self.r.get(k)

    def mget(self, *keys):
        return self.r.mget(*keys)

    def set(self, k, v, ex=None):
        return self.r.set(k, v, ex=ex) if ex else self.r.set(k, v)

    def delete(self, *keys):
        return self.r.delete(*keys)

    def incr(self, k):
        return self.r.incr(k)

    def hset(self, k, field, value):
        return self.r.hset(k, field, value)

    def hget(self, k, field):
        return self.r.hget(k, field)

    def hgetall(self, k):
        return self.r.hgetall(k) or {}

    def hdel(self, k, *fields):
        return self.r.hdel(k, *fields)

    def sadd(self, k, *members):
        return self.r.sadd(k, *members)

    def smembers(self, k):
        return set(self.r.smembers(k) or [])


_store = None


def store():
    global _store
    if _store is None:
        url = os.environ.get("KV_REST_API_URL") or os.environ.get("UPSTASH_REDIS_REST_URL")
        token = os.environ.get("KV_REST_API_TOKEN") or os.environ.get("UPSTASH_REDIS_REST_TOKEN")
        _store = RedisStore(url, token) if url and token else LocalStore(os.environ.get("LOCAL_DB"))
    return _store


def jget(k):
    v = store().get(k)
    try:
        return json.loads(v) if v else None
    except Exception:
        return None


def jset(k, obj, ex=None):
    store().set(k, json.dumps(obj, ensure_ascii=False, separators=(",", ":")), ex=ex)


def jload(v, default=None):
    try:
        return json.loads(v) if v else default
    except Exception:
        return default
