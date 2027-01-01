# -*- coding: utf-8 -*-
"""
ELR-SELLM Phase P2-8：联网参考通道（SearchAdapter）
---------------------------------------------------

核心原则（铁律）：搜索结果永不直接采信 → 必须经过
  F+.1 消化（上下文对齐 + 语义过滤） →
  B.3 抽取（候选规则/知识片段） →
  D.2 验证（一致性/独立性/相关性裁决） →
  最终入规则图（或归档为候选待审）。

本模块只负责：
  1. 提供可插拔搜索后端（当前仅内置 "echo" 模拟后端 + 可选 duckduckgo py 后端）
  2. 把搜索结果包装为统一候选格式供右脑 F+.1/B.3 消费
  3. 标记每条候选的来源可信度（source_trust）

不负责：
  - 规则抽取（B.3 负责）
  - 验证裁决（D.2 负责）
  - 规则入库（RuleStore 负责）

设计要点：
  - 零联网必需：所有后端都是可选的，默认 "echo"（直接返回查询词本身做候选）
  - 纯标准库（+ duckduckgo-py 可选延迟导入）
  - 降级三态：无后端 → note=no_backend；后端超时 → note=timeout；返回空 → note=empty
  - 候选格式统一：{source, title, snippet, url, source_trust(0.0-1.0), domain_hint, raw}
"""

from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Optional


DEFAULT_MAX_RESULTS = 5           # 默认最多返回 5 条候选
DEFAULT_TIMEOUT = 10              # 搜索后端超时（秒）

# 来源可信度锚点（可训练/可配置）
SOURCE_TRUST = {
    "echo": 0.0,                  # 纯模拟/占位
    "duckduckgo": 0.3,            # 搜索引擎摘要（可作启发但不采信）
    "wikipedia": 0.6,             # 维基百科条目
    "arxiv": 0.7,                 # arXiv 预印本
    "elr_edge_rag": 0.75,         # Edge-RAG 本地 BM25 + Cosine 重排结果
    "elr_local": 1.0,            # ELR 自身规则库/经验
}

# Edge-RAG 服务默认地址（跟随 Edge 部署在同一容器内）
EDGE_RAG_DEFAULT_URL = "http://127.0.0.1:8089/api/v1/search"


class SearchAdapter:
    """
    联网参考通道。后端可插拔，默认 echo 模式（离线可用）。

    用法：
        sa = SearchAdapter(backend="echo")
        results = sa.search("一元二次方程求根公式", domain="math", max_results=3)
        # 返回候选列表供右脑 F+.1/B.3 消化
    """

    def __init__(self, backend: str = "echo",
                 max_results: int = DEFAULT_MAX_RESULTS,
                 timeout: int = DEFAULT_TIMEOUT,
                 backend_fn: Optional[Callable] = None,
                 edge_rag_url: Optional[str] = None) -> None:
        self.backend_name = backend
        self.max_results = int(max_results)
        self.timeout = int(timeout)
        self._custom_backend = backend_fn
        self._edge_rag_url = edge_rag_url or EDGE_RAG_DEFAULT_URL
        self.last_search_stats: Dict[str, Any] = {"note": "never_called"}

    # ------------------------------------------------------------
    # 统一入口
    # ------------------------------------------------------------

    def search(self, query: str,
               domain: Optional[str] = None,
               max_results: Optional[int] = None) -> Dict[str, Any]:
        """
        执行一次搜索并返回统一候选格式。

        Args:
            query: 搜索词（通常是右脑推理时碰到的未知实体/概念）
            domain: 可选域提示（math/physics/logic/social/economy）
            max_results: 覆盖默认 max_results

        Returns:
            {"ok": bool, "note": str, "candidates": [候选 dict], "source": str, "ms": int}
            每个候选 dict 格式：
              {"source": str, "title": str, "snippet": str, "url": str,
               "source_trust": float, "domain_hint": str|None, "raw": Any}
        """
        t0 = time.time()
        limit = max_results or self.max_results

        try:
            candidates = self._dispatch(query, domain, limit)
        except Exception as e:
            self.last_search_stats = {"note": "search_failed: {0}: {1}".format(
                type(e).__name__, e), "ms": int((time.time() - t0) * 1000)}
            return {"ok": False, "note": self.last_search_stats["note"],
                    "candidates": [], "source": self.backend_name,
                    "ms": self.last_search_stats["ms"]}

        ms = int((time.time() - t0) * 1000)
        self.last_search_stats = {"note": "ok" if candidates else "empty",
                                   "count": len(candidates), "ms": ms}

        return {"ok": True, "note": self.last_search_stats["note"],
                "candidates": candidates, "source": self.backend_name, "ms": ms}

    # ------------------------------------------------------------
    # 内部：后端分发
    # ------------------------------------------------------------

    def _dispatch(self, query: str, domain: Optional[str],
                  limit: int) -> List[Dict[str, Any]]:
        if self._custom_backend is not None:
            raw = self._custom_backend(query, domain, limit)
            return self._normalize(raw, source="custom")

        if self.backend_name == "echo":
            return self._echo_backend(query, domain, limit)
        if self.backend_name == "duckduckgo":
            return self._duckduckgo_backend(query, domain, limit)
        if self.backend_name == "elr_edge_rag":
            return self._elr_edge_rag_backend(query, domain, limit)
        if callable(self.backend_name):
            raw = self.backend_name(query, domain, limit)
            return self._normalize(raw, source="callable")

        # 未知后端 → 降级回 echo（保证离线可用）
        return self._echo_backend(query, domain, limit)

    # ------------------------------------------------------------
    # 内置后端
    # ------------------------------------------------------------

    def _echo_backend(self, query: str, domain: Optional[str],
                      limit: int) -> List[Dict[str, Any]]:
        """
        echo 后端（默认）：直接把查询词包装为候选返回。
        用于离线测试/开发阶段——候选经过 F+.1 消化 + B.3 抽取 + D.2 验证链后，
        可信度极低（source_trust=0.0），必然触发「不可采信」裁决，验证右链路正常工作。
        """
        return [self._candidate(
            source="echo",
            title="echo: " + query[:80],
            snippet=query,
            url="echo://local/" + query,
            source_trust=SOURCE_TRUST.get("echo", 0.0),
            domain_hint=domain,
            raw={"query": query})]

    def _duckduckgo_backend(self, query: str, domain: Optional[str],
                            limit: int) -> List[Dict[str, Any]]:
        """
        duckduckgo 后端（可选）：延迟导入 duckduckgo-py。
        网络不可用或包未安装时降级回 echo 并标注 note。
        """
        try:
            from duckduckgo_search import DDGS  # type: ignore
        except ImportError:
            self.last_search_stats = {"note": "duckduckgo_not_installed"}
            return self._echo_backend(query, domain, limit)

        try:
            with DDGS(timeout=self.timeout) as ddgs:
                raw = list(ddgs.text(query, max_results=limit))
            return self._normalize(raw, source="duckduckgo")
        except Exception:
            self.last_search_stats = {"note": "duckduckgo_timeout"}
            return self._echo_backend(query, domain, limit)

    def _elr_edge_rag_backend(self, query: str, domain: Optional[str],
                              limit: int) -> List[Dict[str, Any]]:
        """
        Edge-RAG 后端：HTTP POST 到本地 Edge-RAG 服务（127.0.0.1:8089）。
        Edge-RAG 是随 Edge 部署的轻量 RAG 沙箱，执行 BM25 + Cosine 重排。

        降级策略（三态）：
          - 服务未启动 / 端口不通 → note=edge_rag_unreachable → fallback echo
          - 服务返回 ok=false / results=[] → note=edge_rag_empty → fallback echo
          - 正常返回 → 转换 Edge-RAG SearchResponse → 候选列表
        """
        try:
            import urllib.request
            import json

            payload = json.dumps({
                "query": query,
                "domain": domain or "",
                "max_results": limit,
                "min_score": 0.1,
            }).encode("utf-8")

            req = urllib.request.Request(
                self._edge_rag_url,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            # timeout 秒
            resp = urllib.request.urlopen(req, timeout=self.timeout)
            body = json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            # 网络层异常（连接拒绝、超时、DNS）
            self.last_search_stats = {"note": "edge_rag_unreachable: {0}: {1}".format(
                type(e).__name__, str(e)[:80])}
            return self._echo_backend(query, domain, limit)

        if not body.get("ok") or not body.get("results"):
            self.last_search_stats = {"note": "edge_rag_empty"}
            return self._echo_backend(query, domain, limit)

        # 转换 Edge-RAG SearchResponse → SearchAdapter 候选格式
        candidates: List[Dict[str, Any]] = []
        for r in body["results"]:
            src = r.get("source", {}) or {}
            trust = SOURCE_TRUST.get("elr_edge_rag", 0.75)
            # score 越高 → source_trust 越高（规则重排分直接反映可信度）
            score = r.get("score", 0.0)
            adjusted_trust = min(1.0, trust * (0.5 + 0.5 * score))

            candidates.append(self._candidate(
                source="elr_edge_rag",
                title=src.get("title", "") or r.get("text", "")[:60],
                snippet=r.get("text", "")[:500],
                url=src.get("url", ""),
                source_trust=adjusted_trust,
                domain_hint=domain,
                raw={
                    "chunk_id": r.get("chunk_id"),
                    "score": score,
                    "score_breakdown": r.get("score_breakdown"),
                    "query_expansion": body.get("query_expansion", []),
                    "suggest_escalation": body.get("suggest_escalation", False),
                },
            ))

        self.last_search_stats = {
            "note": "ok",
            "count": len(candidates),
            "latency_ms": body.get("latency_ms"),
            "source_from_edge": body.get("source"),
            "escalation_suggested": body.get("suggest_escalation", False),
        }
        return candidates

    # ------------------------------------------------------------
    # 工具：候选构造 + 标准化
    # ------------------------------------------------------------

    @staticmethod
    def _candidate(source: str, title: str, snippet: str, url: str,
                   source_trust: float, domain_hint: Optional[str],
                   raw: Any) -> Dict[str, Any]:
        return {
            "source": source,
            "title": title or "",
            "snippet": snippet or "",
            "url": url or "",
            "source_trust": max(0.0, min(1.0, float(source_trust))),
            "domain_hint": domain_hint,
            "raw": raw,
        }

    @classmethod
    def _normalize(cls, raw: Any, source: str) -> List[Dict[str, Any]]:
        """把后端返回的任意格式转成统一候选列表。"""
        trust = SOURCE_TRUST.get(source, 0.2)
        out: List[Dict[str, Any]] = []

        if raw is None:
            return out

        if isinstance(raw, list):
            items = raw
        else:
            items = [raw]

        for item in items:
            if isinstance(item, dict):
                # duckduckgo 返回 {"title": ..., "body": ..., "href": ...}
                title = item.get("title", "") or item.get("t", "") or ""
                snippet = item.get("snippet", "") or item.get("body", "") or item.get("AbstractText", "") or ""
                url = item.get("url", "") or item.get("href", "") or item.get("link", "") or ""
                out.append(cls._candidate(
                    source=source, title=title[:200], snippet=snippet[:500],
                    url=url, source_trust=trust, domain_hint=None, raw=item))
            elif isinstance(item, str):
                out.append(cls._candidate(
                    source=source, title=item[:80], snippet=item[:500],
                    url="", source_trust=trust, domain_hint=None, raw=item))

        return out


# ============================================================
# 自测入口（echo 后端 + duckduckgo 降级验证）
# ============================================================
if __name__ == "__main__":
    import sys
    _proj_root = __import__("os").path.dirname(
        __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
    if _proj_root not in sys.path:
        sys.path.insert(0, _proj_root)

    sa = SearchAdapter(backend="echo")
    r = sa.search("一元二次方程求根公式", domain="math", max_results=3)
    print("echo:", r["ok"], r["note"], "| candidates:", len(r["candidates"]),
          "| ms:", r["ms"])
    for c in r["candidates"]:
        print("  - trust={0} title={1}".format(c["source_trust"], c["title"]))

    # 未知后端 → 降级 echo
    sa2 = SearchAdapter(backend="nonexistent_backend")
    r2 = sa2.search("test")
    print("unknown backend degrades to echo:", r2["source"], r2["candidates"][0]["source"])
