# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""`PubMed Central`_ (PMC) is NCBI's open-access full-text archive of
biomedical and life-sciences literature.  The engine pages through an
``esearch`` PMCID set and reads the JATS article metadata (title, abstract,
authors, DOI, journal) out of ``efetch``; the full-article PDF link is
resolved against the PMC Open Access subset on `AWS S3`_ when the article
ships one.

.. _PubMed Central: https://pmc.ncbi.nlm.nih.gov/
.. _AWS S3: https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/

Configuration
=============

``searx/settings.yml`` is upstream-frozen on this fork -- register the engine
in the deployment's own settings file:

.. code:: yaml

   - name: pubmed central
     engine: pubmed_central
     shortcut: pmc

An optional NCBI ``api_key`` (free E-utilities registration) raises the
shared 3 req/s rate limit of the anonymous tier.
"""

import typing as t
from datetime import datetime
from urllib.parse import quote, urlencode

from lxml import etree

from searx.network import Request, get, multi_requests
from searx.result_types import EngineResults
from searx.utils import ElementType, extract_text

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams


about = {
    "website": "https://pmc.ncbi.nlm.nih.gov/",
    "wikidata_id": "Q229883",
    "official_api_documentation": "https://www.ncbi.nlm.nih.gov/books/NBK25501/",
    "use_official_api": True,
    "require_api_key": False,
    "results": "JSON",
}

categories = ["science", "scientific publications"]
paging = True
page_size = 50
api_key: str = ""

eutils_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
pmc_url = "https://pmc.ncbi.nlm.nih.gov/articles"
oa_s3_url = "https://pmc-oa-opendata.s3.amazonaws.com"


def request(query: str, params: "OnlineParams") -> None:
    args = {
        "db": "pmc",
        "term": query,
        "retmode": "json",
        "sort": "relevance",
        "retmax": page_size,
        "retstart": (params["pageno"] - 1) * page_size,
    }
    if api_key:
        args["api_key"] = api_key
    esearch_url = f"{eutils_url}/esearch.fcgi?{urlencode(args)}"
    idlist = get(esearch_url, timeout=5).json().get("esearchresult", {}).get("idlist", [])
    if not idlist:
        params["url"] = None
        return

    efetch_args = {"db": "pmc", "retmode": "xml", "id": ",".join(idlist)}
    if api_key:
        efetch_args["api_key"] = api_key
    params["url"] = f"{eutils_url}/efetch.fcgi?{urlencode(efetch_args)}"


def response(resp: "SXNG_Response") -> EngineResults:
    records = _article_records(resp.content)
    pdf_urls = _oa_pdf_urls(records)

    res = EngineResults()
    for pmcid, record in records.items():
        res.add(
            res.types.Paper(
                url=f"{pmc_url}/PMC{pmcid}/",
                pdf_url=pdf_urls.get(pmcid, ""),
                **record,
            )
        )
    return res


def _article_records(content: bytes) -> dict[str, dict[str, t.Any]]:
    """Parse the efetch JATS article set into Paper fields, keyed by PMCID.

    JATS DTD: https://dtd.nlm.nih.gov/publishing/
    """
    records: dict[str, dict[str, t.Any]] = {}
    for article in etree.XML(content).xpath("/pmc-articleset/article"):
        meta = article.find("./front/article-meta")
        if meta is None:
            continue
        pmcid = meta.findtext("./article-id[@pub-id-type='pmcid']")
        if not pmcid:
            continue
        records[pmcid.removeprefix("PMC")] = {
            "title": extract_text(meta.find("./title-group/article-title"), allow_none=True) or "",
            "content": _abstract_text(meta),
            "journal": extract_text(
                article.find("./front/journal-meta/journal-title-group/journal-title"), allow_none=True
            )
            or "",
            "issn": article.xpath("./front/journal-meta/issn/text()"),
            "authors": _author_names(meta),
            "doi": meta.findtext("./article-id[@pub-id-type='doi']") or "",
            "type": meta.findtext("./article-categories/subj-group/subject")
            or article.get("article-type", ""),
            "publishedDate": _pub_date(meta),
        }
    return records


def _abstract_text(meta: ElementType) -> str:
    """Abstract text; structured abstracts read as ``<title>: <text>`` runs."""
    parts: list[str] = []
    for node in meta.xpath("./abstract/p | ./abstract/sec"):
        if node.tag == "sec":
            label = extract_text(node.find("title"), allow_none=True) or ""
            body = " ".join(filter(None, (extract_text(p, allow_none=True) for p in node.xpath(".//p"))))
            text = f"{label}: {body}" if label and body else body or label
        else:
            text = extract_text(node, allow_none=True) or ""
        if text:
            parts.append(text)
    return " ".join(parts)


def _author_names(meta: ElementType) -> list[str]:
    names: list[str] = []
    for name in meta.xpath("./contrib-group/contrib[@contrib-type='author']/name"):
        full = " ".join(filter(None, (name.findtext("given-names"), name.findtext("surname"))))
        if full:
            names.append(full)
    return names


def _pub_date(meta: ElementType) -> datetime | None:
    """The electronic publication date, the print date as the fallback."""
    for pub_type in ("epub", "ppub"):
        node = meta.find(f"./pub-date[@pub-type='{pub_type}']")
        if node is None:
            node = meta.find(f"./pub-date[@date-type='{pub_type}']")
        if node is None:
            continue
        try:
            return datetime(
                int(node.findtext("year", "")),
                int(node.findtext("month", "1")),
                int(node.findtext("day", "1")),
            )
        except ValueError:
            continue
    return None


def _oa_pdf_urls(records: dict[str, dict[str, t.Any]]) -> dict[str, str]:
    """Resolve full-article PDF URLs against the PMC OA subset, keyed by PMCID.

    The S3 bucket lists every artifact as ``PMC<id>.<version>/<file>``; the
    article page links to one version per deposit.  The lowest version that
    ships the plain-text article also carries the complete artifact set, so
    its PDF is the one worth linking.
    """
    list_urls = {
        pmcid: f"{oa_s3_url}/?{urlencode({'list-type': '2', 'prefix': f'PMC{pmcid}.'})}" for pmcid in records
    }
    responses = multi_requests([Request.get(url, timeout=5) for url in list_urls.values()])

    pdf_urls: dict[str, str] = {}
    for pmcid, resp in zip(list_urls, responses):
        if isinstance(resp, Exception) or not resp.ok:
            continue
        pdf = _pick_pdf(resp.content)
        if pdf:
            pdf_urls[pmcid] = pdf
    return pdf_urls


def _pick_pdf(content: bytes) -> str:
    pdf_of_version: dict[int, str] = {}
    text_versions: set[int] = set()

    keys = etree.XML(content).xpath("//*[local-name()='Contents']/*[local-name()='Key']/text()")
    for key in keys:
        version, separator, filename = key.partition("/")
        if not separator:
            continue
        version_num = version.rsplit(".", 1)[-1]
        if not version_num.isdigit():
            continue
        version_num = int(version_num)
        if filename == f"{version}.pdf":
            pdf_of_version[version_num] = f"{oa_s3_url}/{quote(key, safe='/')}"
        elif filename == f"{version}.txt":
            text_versions.add(version_num)

    for version_num in sorted(text_versions):
        if version_num in pdf_of_version:
            return pdf_of_version[version_num]
    return ""
