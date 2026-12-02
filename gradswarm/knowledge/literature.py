"""文献检索（live 参考来源接口）：从 Crossref / arXiv / Semantic Scholar 检索真实文献。

设计原则（与学术诚信闸门一致）：
- 每个源一个 fetcher，返回归一化的 ``Citation`` 字典；字段对齐 ``schema.Citation``；
- 429 / 超时 / 网络异常一律优雅降级：返回空列表并在 ``errors`` 里记录原因，绝不编造；
- 检索不到就回退本地白名单 ``references.yaml``，不凭空生成作者/期刊/年份/DOI；
- 归一化结果里 ``exists=True`` 表示「确实从该源官方接口取回」，``verified_by`` 记
  crossref（有 DOI）/ manual（其余机器核验），``checked_at`` 记当下时间。

知乎不是学术题录源（无公开论文检索 API），故不纳入；可作为后续「中文参考链接」的
额外渠道单独处理，避免把问答页当作可核验参考文献。
"""
from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET
from typing import Callable

import requests

from gradswarm.core.schema import now_iso

_UA = {"User-Agent": "gradswarm/0.1 (research tool; mailto:student@example.edu)"}

_ATOM = "{http://www.w3.org/2005/Atom}"
_ARXIV = "{http://arxiv.org/schemas/atom}"


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


# --------------------------------------------------------------------------- #
# fetchers
# --------------------------------------------------------------------------- #
def search_crossref(query: str, max_results: int = 5, timeout: float = 8.0) -> list[dict]:
    """Crossref ``/works`` 检索；返回归一化引用 dict 列表。"""
    resp = requests.get(
        "https://api.crossref.org/works",
        params={"query.bibliographic": query, "rows": max_results},
        headers=_UA, timeout=timeout,
    )
    resp.raise_for_status()
    items = (resp.json().get("message") or {}).get("items", [])
    out: list[dict] = []
    for it in items:
        title = _clean((it.get("title") or [""])[0])
        if not title:
            continue
        authors = [
            _clean(f"{a.get('given', '')} {a.get('family', '')}").strip()
            for a in it.get("author", [])
        ]
        year = None
        for key in ("published-print", "published-online", "published"):
            d = it.get(key, {}).get("date-parts", [[None]])
            if d and d[0] and d[0][0]:
                year = int(d[0][0])
                break
        doi = it.get("DOI", "")
        venue = _clean((it.get("container-title") or [""])[0])
        out.append({
            "title": title,
            "authors": [a for a in authors if a],
            "venue": venue,
            "year": year,
            "doi": doi,
            "url": it.get("URL", "") or (f"https://doi.org/{doi}" if doi else ""),
            "source": "crossref",
        })
    return out


def search_arxiv(query: str, max_results: int = 5, timeout: float = 8.0) -> list[dict]:
    """arXiv Atom API 检索；解析 entry 为归一化引用。单次请求，失败即由上层降级。"""
    url = "http://export.arxiv.org/api/query"
    try:
        resp = requests.get(
            url,
            params={"search_query": f"all:{query}", "max_results": max_results, "start": 0},
            headers=_UA, timeout=timeout,
        )
        resp.raise_for_status()
        return _parse_arxiv(resp.text)
    except (requests.RequestException, ET.ParseError) as exc:
        raise exc


def _parse_arxiv(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    out: list[dict] = []
    for entry in root.findall(f"{_ATOM}entry"):
        title = _clean(entry.findtext(f"{_ATOM}title"))
        if not title:
            continue
        authors = [
            _clean(a.findtext(f"{_ATOM}name"))
            for a in entry.findall(f"{_ATOM}author")
        ]
        published = _clean(entry.findtext(f"{_ATOM}published"))
        year = int(published[:4]) if published[:4].isdigit() else None
        abs_url = _clean(entry.findtext(f"{_ATOM}id"))
        doi = _clean(entry.findtext(f"{_ARXIV}doi"))
        out.append({
            "title": title,
            "authors": [a for a in authors if a],
            "venue": "arXiv",
            "year": year,
            "doi": doi,
            "url": abs_url or f"https://arxiv.org/abs/{_clean(entry.findtext(f'{_ATOM}id'))}",
            "source": "arxiv",
        })
    return out


def search_semantic_scholar(query: str, max_results: int = 5, timeout: float = 8.0) -> list[dict]:
    """Semantic Scholar Graph API 检索；无 key 时限流较严，429 优雅降级为空。"""
    resp = requests.get(
        "https://api.semanticscholar.org/graph/v1/paper/search",
        params={
            "query": query, "limit": max_results,
            "fields": "title,authors,year,externalIds,url,venue",
        },
        headers=_UA, timeout=timeout,
    )
    resp.raise_for_status()
    out: list[dict] = []
    for it in (resp.json().get("data") or []):
        title = _clean(it.get("title"))
        if not title:
            continue
        ext = it.get("externalIds") or {}
        doi = ext.get("DOI", "")
        venue = _clean(it.get("venue"))
        if not venue and ext.get("ArXiv"):
            venue = "arXiv"
        out.append({
            "title": title,
            "authors": [a.get("name", "") for a in it.get("authors", []) if a.get("name")],
            "venue": venue,
            "year": it.get("year"),
            "doi": doi,
            "url": it.get("url", "") or (f"https://doi.org/{doi}" if doi else ""),
            "source": "semantic_scholar",
        })
    return out


SOURCES: dict[str, Callable[..., list[dict]]] = {
    "crossref": search_crossref,
    "arxiv": search_arxiv,
    "semantic_scholar": search_semantic_scholar,
}

SOURCE_LABELS = {
    "crossref": "Crossref",
    "arxiv": "arXiv",
    "semantic_scholar": "Semantic Scholar",
}


# --------------------------------------------------------------------------- #
# 归一化 + 统一入口
# --------------------------------------------------------------------------- #
def normalize(item: dict) -> dict:
    """把 fetcher 返回的 dict 归一化为 schema.Citation 兼容字段（id 由调用方分配）。"""
    source = item.get("source", "")
    verified_by = "crossref" if source == "crossref" else "manual"
    raw_bits = [item.get("title", "")]
    if item.get("venue"):
        raw_bits.append(str(item["venue"]))
    if item.get("year"):
        raw_bits.append(f"({item['year']})")
    if item.get("url"):
        raw_bits.append(str(item["url"]))
    return {
        "raw": "，".join(raw_bits),
        "title": item.get("title", ""),
        "authors": list(item.get("authors", [])),
        "venue": item.get("venue", ""),
        "year": item.get("year"),
        "doi": item.get("doi", ""),
        "url": item.get("url", ""),
        "exists": True,
        "verified_by": verified_by,
        "checked_at": now_iso(),
    }


def build_query(topic) -> str:
    """从题目提取可检索的英文技术词（Crossref 对中文模糊匹配差，需英文/缩写词）。

    优先 ``title_en`` 与 keyword 里的 ASCII 技术词（RISC-V、AXI4、React…），
    丢弃纯中文词，避免“五级流水”被模糊匹配成“梯级水电站”这类无关结果。
    """
    tokens: list[str] = []
    seen: set[str] = set()

    def _push(seq):
        for raw in seq or []:
            for tok in re.split(r"[^\w.+-]+", str(raw)):
                tok = tok.strip(".-+")
                # 保留含字母/数字的技术词；过滤纯中文与过短/过长噪声
                if not tok or tok.lower() in seen:
                    continue
                if re.search(r"[A-Za-z0-9]", tok) and 1 < len(tok) <= 40:
                    seen.add(tok.lower())
                    tokens.append(tok)

    _push([getattr(topic, "title_en", "") or ""])
    _push(getattr(topic, "keywords", None) or [])
    if not tokens:  # 兜底：从标题里抽 ASCII 片段
        _push([getattr(topic, "title", "") or ""])
    return " ".join(tokens[:8]) if tokens else ""


def search_literature(
    query: str,
    sources: list[str] | tuple[str, ...] | None = None,
    max_results: int = 5,
    timeout: float = 8.0,
) -> dict:
    """跨源并行检索，返回 ``{results, errors}``；单源失败不影响其它源。

    三源并发执行，整体耗时约等于最慢的单个源（约一个 timeout），
    而非各源超时相加；每个源的异常都被捕获并记录到 errors。
    """
    selected = list(sources) if sources else ["crossref", "arxiv", "semantic_scholar"]
    results: list[dict] = []
    errors: dict[str, str] = {}
    seen_titles: set[str] = set()

    valid = [name for name in selected if name in SOURCES]
    for name in selected:
        if name not in SOURCES:
            errors[name] = f"未知来源：{name}"

    def _run_one(name: str):
        return name, SOURCES[name](query, max_results=max_results, timeout=timeout)

    with ThreadPoolExecutor(max_workers=max(1, len(valid))) as executor:
        future_map = {executor.submit(_run_one, name): name for name in valid}
        for future, name in future_map.items():
            try:
                _, items = future.result()
                for it in items:
                    norm = normalize(it)
                    key = (norm["doi"] or norm["title"]).lower()
                    if norm["title"] and key not in seen_titles:
                        seen_titles.add(key)
                        results.append(norm)
            except Exception as exc:  # noqa: BLE001 - 单源失败降级，不中断整体
                errors[name] = f"{type(exc).__name__}: {str(exc)[:160]}"

    return {"results": results, "errors": errors}
