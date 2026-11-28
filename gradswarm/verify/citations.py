"""参考文献存在性核验（学术诚信硬闸门）。

- 有 DOI：走 Crossref ``api.crossref.org/works/<doi>``，200 才置 ``exists=True``；
- 无 DOI 有 URL：区分条目页与站点根。只有**具体条目页**返回 200 才算证实；
  URL 路径为空或仅 ``/`` 的，即使站点可达也只能记 ``exists=None``、``verified_by='none'``，
  并在 ``raw`` 末尾补“（站点可达，具体条目待核）”；
- 超时 / 异常 / 404 一律不证实；``verified_by`` 保持 ``none``；
- ``network=False``（离线 / mock）时不联网，全部保留待核验状态。

说明：schema 的 ``verified_by`` 枚举没有独立的 ``url`` 值；自动 URL 条目页核验通过时
沿用 ``manual``，此处 manual 表示“机器按条目页可达性核验”，不代表人工读过该文献。

原地更新 ``project.thesis.citations``，返回统计 dict。
"""
from __future__ import annotations

from urllib.parse import urlparse

import requests

from gradswarm.core.schema import Project, now_iso


def _crossref_check(doi: str, timeout: float) -> bool:
    resp = requests.get(
        f"https://api.crossref.org/works/{doi}",
        timeout=timeout,
        headers={"User-Agent": "gradswarm/0.1 (mailto:todo@example.org)"},
    )
    return resp.status_code == 200


def _url_reachable(url: str, timeout: float) -> bool:
    for method in ("head", "get"):
        try:
            resp = getattr(requests, method)(
                url, timeout=timeout, allow_redirects=True,
                headers={"User-Agent": "gradswarm/0.1"},
            )
            if resp.status_code < 400:
                return True
        except requests.RequestException:
            continue
    return False


def _is_root_url(url: str) -> bool:
    try:
        path = urlparse(url).path.strip()
    except ValueError:
        return True
    return path in ("", "/")


def verify_citations(project: Project, *, network: bool = True, timeout: float = 8.0) -> dict:
    """核验未决条目；返回 ``{'checked', 'verified', 'unverified'}``。"""
    checked = 0
    verified: list[str] = []
    unverified: list[str] = []

    for cite in project.thesis.citations:
        # crossref/datacite 已确认的不重复核验；manual 结论可被本条规则复核
        if cite.verified_by in ("crossref", "datacite"):
            continue
        checked += 1

        if not network:
            cite.exists = None
            cite.verified_by = "none"
            cite.checked_at = None
            unverified.append(cite.id)
            continue

        ok = False
        source = "none"
        note = ""
        is_root = False
        try:
            if cite.doi:
                ok = _crossref_check(cite.doi.strip(), timeout)
                source = "crossref" if ok else "none"
            elif cite.url:
                if _is_root_url(cite.url):
                    # 站点根不算条目证据：可达也只记待核，exists 保持 None
                    is_root = True
                    reachable = _url_reachable(cite.url.strip(), timeout)
                    source = "none"
                    note = "（站点可达，具体条目待核）" if reachable else "（链接待核）"
                else:
                    ok = _url_reachable(cite.url.strip(), timeout)
                    source = "manual" if ok else "none"
        except requests.RequestException:
            ok = False
            source = "none"
            note = "（链接待核）"

        cite.exists = None if is_root else (bool(ok) if (cite.doi or cite.url) else None)
        cite.verified_by = source
        cite.checked_at = now_iso()
        if note and note not in (cite.raw or ""):
            cite.raw = f"{cite.raw}{note}".strip()
        (verified if ok else unverified).append(cite.id)

    return {"checked": checked, "verified": len(verified), "unverified": unverified}
