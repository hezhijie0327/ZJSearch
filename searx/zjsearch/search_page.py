# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""zjsearch theme: streaming search responses.

A full page load of the search endpoint used to stay blank until every engine
had answered: the upstream ``search()`` view renders the whole results page only
after the search completed.  This module is the FIRST-CLASS search view of the
hijacked entrypoint (``searx/zjsearch/webapp.py`` registers it under the
``search`` endpoint name at ``/api/v1/search``): zjsearch-theme HTML searches
stream instead -- the application shell (head + static boot skeleton) is flushed
right away, the engines run while the browser already shows the loading
state, then the page-data payload and the no-JS fallback close the document.
The SAME route answers the programmatic API (``format=json|csv|rss``) and
everything else (other themes, no-query boots, parse errors) falls through to
the borrowed upstream ``search()`` view.

The one price is a mirror of the context building part of
``webapp.render`` (:py:func:`_render_context`) -- re-sync it when upstream
changes ``render``.
"""

import base64
import json
import re
import typing as t
from io import StringIO

import flask
from flask_babel import gettext
from markupsafe import escape

import searx.webapp as upstream_webapp
from searx import logger, settings
from searx.extended_types import sxng_request
from searx.locales import RTL_LOCALES, match_locale
from searx.webadapter import get_search_query_from_webapp
from searx.webutils import get_translated_errors, highlight_content
from searx.zjsearch.ai.runtime import profile as ai_search
from searx.zjsearch.ranking import result_field

logger = logger.getChild('zjsearch_stream')

THEME = 'zjsearch'

# the template streams the shell first and only blocks on the streamed search
# inside the <noscript>/page-data blocks; the shell is coalesced into one
# chunk (up to the marker comment) so the browser paints the skeleton from a
# single write
SHELL_END = '<!--zjs-shell-->'


_MD_MARKERS = ('#', '|', '*', '`', '[', ']')
_MD_HEADING_RE = re.compile(r"(?m)^(#{1,6})\s+")
_MD_HEADING_MID_RE = re.compile(r"(?<=\s)#{1,6}\s+(?=[A-Za-z0-9\u4e00-\u9fff])")
_MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_MD_LINK_RE = re.compile(r"\[([^\]\[]*)\]\(([^)]{1,2048})\)")
_MD_TABLE_SEP_RE = re.compile(r"(?m)^\s*\|?[\s:|\-]+\|[\s:|\-]*$")
_MD_BOLD_RE = re.compile(r"(?<!\\)\*\*(.+?)\*\*")
_MD_ITALIC_RE = re.compile(r"(?<!\\)\*([^*]+)\*(?!\*)")
_MD_TICKS_RE = re.compile(r"`+([^`]*)`+")


def _strip_result_markdown(text: str) -> str:
    """A fetched page's excerpt rides in as RAW markdown for some engines
    (the fetcher-class ones return the converted document: headings,
    link syntax, table separators), and the reader sees those bytes
    verbatim in every result card.  A CONSERVATIVE cosmetic strip -- only
    the constructs a snippet never wants: headings, images, link syntax,
    separator-only table rows, emphasis markers, backticks.  Text inside
    the constructs is kept; anything else passes through untouched."""
    if not any(marker in text for marker in _MD_MARKERS):
        return text
    text = _MD_HEADING_RE.sub("", text)
    # folded documents (newlines collapsed to spaces) hide headings mid-line
    text = _MD_HEADING_MID_RE.sub("", text)
    text = _MD_IMAGE_RE.sub("", text)
    text = _MD_LINK_RE.sub(r"\1", text)
    text = _MD_TABLE_SEP_RE.sub("", text)
    text = _MD_BOLD_RE.sub(r"\1", text)
    text = _MD_ITALIC_RE.sub(r"\1", text)
    text = _MD_TICKS_RE.sub(r"\1", text)
    return text


class ZjsearchStreamedSearch:
    """Lazy zjsearch HTML search.

    The streaming response flushes the app shell before the engines run; the
    results template touches the properties below only in its second half,
    which triggers :py:meth:`_run` exactly once -- the engines run while the
    browser already shows the boot skeleton.  A failure or a redirect is
    reported as a page payload instead of a HTTP error response, because the
    HTTP status (and the shell) is already out by then.  The result
    post-processing mirrors the HTML branch of the upstream ``search()`` view.
    """

    def __init__(self, search_query, raw_text_query, selected_locale):
        self.search_query = search_query
        self.raw_text_query = raw_text_query
        self.selected_locale = selected_locale
        self._error_message = None
        self._redirect_url = None
        self._data = None

    def _run(self):
        if self._data is not None:
            return
        data = {}
        try:
            import searx.search  # pylint: disable=import-outside-toplevel

            search_obj = searx.search.SearchWithPlugins(self.search_query, sxng_request, sxng_request.user_plugins)
            result_container = search_obj.search()

            # 1. check if the result is a redirect for an external bang
            if result_container.redirect_url:
                self._redirect_url = result_container.redirect_url
                return

            results = result_container.get_ordered_results()

            if self.search_query.redirect_to_first_result and results:
                self._redirect_url = results[0]['url']
                return

            # the same result post-processing as the HTML branch of search()
            current_template = None
            previous_result = None
            for result in results:
                if 'content' in result and result['content']:
                    content = _strip_result_markdown(result['content'][:1024])
                    result['content'] = highlight_content(escape(content), self.search_query.query)
                if 'title' in result and result['title']:
                    title = _strip_result_markdown(result['title'] or '')
                    result['title'] = highlight_content(escape(title), self.search_query.query)
                if current_template != result.template:
                    result.open_group = True
                    if previous_result:
                        previous_result.close_group = True  # pylint: disable=unsupported-assignment-operation
                current_template = result.template
                previous_result = result
            if previous_result:
                previous_result.close_group = True

            # suggestions: use RawTextQuery to get the suggestion URLs with the same bang
            suggestion_urls = list(
                map(
                    lambda suggestion: {
                        'url': self.raw_text_query.changeQuery(suggestion).getFullQuery(),
                        'title': suggestion,
                    },
                    result_container.suggestions,
                )
            )

            correction_urls = list(
                map(
                    lambda correction: {
                        'url': self.raw_text_query.changeQuery(correction).getFullQuery(),
                        'title': correction,
                    },
                    result_container.corrections,
                )
            )

            # engine_timings: get engine response times sorted from slowest to fastest
            engine_timings = sorted(result_container.get_timings(), reverse=True, key=lambda e: e.total)

            data = {
                'results': results,
                'suggestions': suggestion_urls,
                'corrections': correction_urls,
                'answers': result_container.answers,
                'infoboxes': result_container.infoboxes,
                'engine_data': result_container.engine_data,
                'paging': result_container.paging,
                'unresponsive_engines': get_translated_errors(result_container.unresponsive_engines),
                'timings': [(timing.engine, timing.total) for timing in engine_timings],
                'max_response_time': engine_timings[0].total if engine_timings else None,
                'search_language': match_locale(
                    search_obj.search_query.lang,
                    settings['search']['languages'],
                    fallback=sxng_request.preferences.get_value("language"),
                ),
            }
        except Exception:  # pylint: disable=broad-except
            logger.exception('search error')
            self._error_message = gettext('search error')
        finally:
            self._data = data

    # error_message / redirect_url are properties too: the template reads
    # them in its first branch, that access must trigger the search

    @property
    def error_message(self):
        self._run()
        return self._error_message

    @property
    def redirect_url(self):
        self._run()
        return self._redirect_url

    # every property the template reads in its second half; the getters are
    # only reached when the search did not fail and did not redirect

    @property
    def results(self):
        self._run()
        return self._data.get('results', [])

    @property
    def suggestions(self):
        self._run()
        return self._data.get('suggestions', [])

    @property
    def corrections(self):
        self._run()
        return self._data.get('corrections', [])

    @property
    def answers(self):
        self._run()
        return self._data.get('answers', [])

    @property
    def infoboxes(self):
        self._run()
        return self._data.get('infoboxes', [])

    @property
    def engine_data(self):
        self._run()
        return self._data.get('engine_data', {})

    @property
    def paging(self):
        self._run()
        return self._data.get('paging', False)

    @property
    def unresponsive_engines(self):
        self._run()
        return self._data.get('unresponsive_engines', [])

    @property
    def timings(self):
        self._run()
        return self._data.get('timings', [])

    @property
    def max_response_time(self):
        self._run()
        return self._data.get('max_response_time')

    @property
    def search_language(self):
        self._run()
        return self._data.get('search_language')


def _render_context(
    webapp, template_name: str, **kwargs
):  # pylint: disable=unused-argument  # noqa: ARG001 -- upstream render's signature mirror
    # mirror of searx.webapp.render() without the final render_template()
    # call -- helpers are read from the webapp module so this stays in sync
    # by construction; re-check against webapp.render when upstream changes it
    client_settings = webapp.get_client_settings()
    kwargs['client_settings'] = base64.b64encode(json.dumps(client_settings).encode('utf-8')).decode('utf-8')
    kwargs['preferences'] = sxng_request.preferences
    kwargs.update(client_settings)

    # values from the HTTP requests
    kwargs['endpoint'] = 'results' if 'q' in kwargs else sxng_request.endpoint
    kwargs['cookies'] = sxng_request.cookies
    kwargs['errors'] = sxng_request.errors
    kwargs['link_token'] = webapp.link_token.get_token()

    kwargs['categories_as_tabs'] = list(settings['categories_as_tabs'].keys())
    kwargs['categories'] = webapp.get_enabled_categories(settings['categories_as_tabs'].keys())
    kwargs['DEFAULT_CATEGORY'] = webapp.DEFAULT_CATEGORY

    # i18n
    kwargs['sxng_locales'] = [l for l in webapp.sxng_locales if l[0] in settings['search']['languages']]

    locale = sxng_request.preferences.get_value('locale')
    kwargs['locale_rfc5646'] = webapp._get_locale_rfc5646(locale)  # pylint: disable=protected-access

    if locale in RTL_LOCALES and 'rtl' not in kwargs:
        kwargs['rtl'] = True

    if 'current_language' not in kwargs:
        kwargs['current_language'] = webapp.parse_lang(sxng_request.preferences, {}, webapp.RawTextQuery('', []))

    # values from settings
    kwargs['search_formats'] = [x for x in settings['search']['formats'] if x != 'html']
    kwargs['instance_name'] = webapp.get_setting('general.instance_name')
    kwargs['searxng_version'] = webapp.VERSION_STRING
    kwargs['searxng_git_url'] = webapp.GIT_URL
    kwargs['enable_metrics'] = webapp.get_setting('general.enable_metrics')
    kwargs['get_setting'] = webapp.get_setting
    kwargs['get_pretty_url'] = webapp.get_pretty_url

    # values from settings: donation_url
    donation_url = webapp.get_setting('general.donation_url')
    if donation_url is True:
        # the /info/<locale>/donate page is gone: a deployment that set
        # `true` gets no link (it must name its own donation URL)
        donation_url = ""
    kwargs['donation_url'] = donation_url

    # helpers to create links to other pages
    kwargs['url_for'] = webapp.custom_url_for  # override url_for function in templates
    kwargs['image_proxify'] = webapp.image_proxify
    kwargs['favicon_url'] = webapp.favicons.favicon_url
    kwargs['cache_url'] = settings['ui']['cache_url']
    kwargs['get_result_template'] = webapp.get_result_template
    kwargs['opensearch_url'] = (
        webapp.url_for('opensearch')
        + '?'
        + webapp.urlencode(
            {
                'method': sxng_request.preferences.get_value('method'),
                'autocomplete': sxng_request.preferences.get_value('autocomplete'),
            }
        )
    )
    kwargs['urlparse'] = webapp.urlparse

    # The AI capability payloads (globals.ai / globals.ai_search) are NOT
    # render kwargs: the data macro pulls them from the zjs_ai_capabilities
    # jinja global (see searx/zjsearch/ai/__init__.py) so every render path
    # -- homepage included -- carries them behind each feature flag.
    # AI search takeover active for THIS request (ai=1 + capability): the
    # client renders the agent experience instead of the classic results
    kwargs['ai_mode'] = sxng_request.form.get('ai') == '1' and ai_search.capability() is not None

    return kwargs


class ZjsearchAiModeSearch(ZjsearchStreamedSearch):
    """AI search mode (``ai=1``): the raw query's engine fan-out is SKIPPED
    -- every search on this page is driven by the agent (``POST /api/v1/runs``),
    so running the classic search would double the engine load and duplicate
    the results.  The payload resolves immediately with an empty result set;
    the client renders the agent experience and falls back to the classic
    page itself when the AI capability is missing."""

    def _run(self):
        if self._data is not None:
            return
        self._data = {
            'search_language': match_locale(
                self.search_query.lang,
                settings['search']['languages'],
                fallback=sxng_request.preferences.get_value("language"),
            ),
        }


def _search_stream_response(search_query, raw_text_query, selected_locale, streamed=None) -> flask.Response:
    """Build the streaming response for a zjsearch HTML search."""
    if streamed is None:
        streamed = ZjsearchStreamedSearch(search_query, raw_text_query, selected_locale)
    context = _render_context(
        upstream_webapp,
        'results.html',
        # fmt: off
        q=sxng_request.form['q'],
        selected_categories=search_query.categories,
        pageno=search_query.pageno,
        time_range=search_query.time_range or '',
        timeout_limit=sxng_request.form.get('timeout_limit', None),
        current_language=selected_locale,
        streamed=streamed,
        # fmt: on
    )
    template = flask.current_app.jinja_env.get_template('{}/results.html'.format(context['theme']))

    # recovery payload for a late-chunk serialization failure: the leading
    # </script> closes a script the failure may have left open (a stray end
    # tag is dropped by the HTML parser otherwise) and a clean page_error
    # payload follows; the client prefers the last parseable #page-data, so
    # it recovers even when the failed attempt left a broken script behind
    _late_chunk_recovery = (
        '</script>'
        '<script id="page-data" type="application/json">'
        '{%- from "zjsearch/data/macros.html" import page_error with context -%}'
        '{{ page_error(message) }}'
        '</script>'
        '<script data-cfasync="false">'
        'if (window.__zjsPageData) { window.__zjsPageData(); }'
        ' else { document.dispatchEvent(new CustomEvent("zjs:page-data")); }'
        '</script>'
    )

    def generate():
        # buffer the whole early shell and flush it as ONE chunk at the
        # <!--zjs-shell--> end marker (boot skeleton + boot-data land in a
        # single write); after the marker the late chunks stream raw
        buf: list[str] = []
        shell_done = False
        try:
            for chunk in template.stream(context):
                if buf is not None:
                    buf.append(chunk)
                    if SHELL_END in chunk:
                        yield ''.join(buf)
                        buf = None
                        shell_done = True
                else:
                    yield chunk
            if buf:
                yield ''.join(buf)
        except Exception as exc:  # pylint: disable=broad-except
            # a serialization error after the shell (a malformed result field
            # reaching a macro) must not leave the client pending forever: it
            # booted into the pending payload, so close with a page_error the
            # router understands -- a bare truncation would hang the skeleton
            logger.exception('zjsearch_stream: late chunk failed: %s', exc)
            if shell_done:
                recovery = flask.current_app.jinja_env.from_string(_late_chunk_recovery)
                # the message reaches the BROWSER (the client renders it
                # verbatim): a fixed locale string -- str(exc) would publish
                # template paths / msgspec field names to an anonymous client
                yield recovery.render(context, message='')

    def _utf8_safe(iterator: t.Iterator[str]) -> t.Iterator[bytes]:
        """Yield UTF-8 bytes with lone surrogates scrubbed ('?'): a live
        engine's broken title (an unpaired ``\\ud835`` in the source JSON)
        must not kill the whole streamed page at the WSGI encode step --
        werkzeug raises UnicodeEncodeError and the response dies mid-flight
        past every recovery this module owns (found by the audit round,
        2026-11; the same guard rides the AI NDJSON lanes,
        ``ai.api.http._utf8_safe``)."""
        for chunk in iterator:
            yield chunk.encode("utf-8", "replace")

    response = flask.Response(flask.stream_with_context(_utf8_safe(generate())), mimetype='text/html')
    # ask reverse proxies to pass the early shell through unbuffered
    response.headers['X-Accel-Buffering'] = 'no'
    return response


def _score_ordered(container: t.Any) -> None:
    """Re-seed the container's sorted cache with the raw score order.

    The PROGRAMMATIC API serves the ranking itself, not the page's
    same-category display clustering: a browser re-sorts client-side, an
    API consumer has no client.  JSON, CSV and RSS all read the
    container's cache, so one seed covers every shape."""
    ordered = container.get_ordered_results()
    if not hasattr(container, "_main_results_sorted"):
        # upstream renamed the cache field: the API falls back to the
        # display order instead of silently losing the raw score order
        logger.warning("zjsearch api search: ResultContainer has no _main_results_sorted; raw score order unavailable")
        return
    container._main_results_sorted = sorted(  # pylint: disable=protected-access
        ordered,
        key=lambda result: float(result_field(result, "score", 0) or 0),
        reverse=True,
    )


def _format_response(output_format: str) -> t.Any:
    """``/api/v1/search?format=json|csv|rss`` -- the classic meta-search as
    a programmatic API.  The same route serves the HTML page, so the
    format is the ONLY switch: json is the default API shape, csv and rss
    keep upstream parity (the CSV attachment and the opensearch RSS
    document)."""
    from searx import webutils  # pylint: disable=import-outside-toplevel
    from searx.exceptions import SearxParameterException  # pylint: disable=import-outside-toplevel

    if output_format not in ("json", "csv", "rss"):
        return flask.jsonify({"error": "format must be json|csv|rss"}), 422
    # the deployment decides which shapes it serves: a format the settings
    # do not list is refused, exactly like the upstream /search does
    formats = (settings.get("search") or {}).get("formats") or []
    if formats and output_format not in formats:
        return flask.jsonify({"error": f"format {output_format} is not enabled on this instance"}), 403
    if not sxng_request.form.get("q"):
        return flask.jsonify({"error": "q required"}), 400
    try:
        search_query, _raw, _sugg, _answers, _locale = get_search_query_from_webapp(
            sxng_request.preferences, sxng_request.form
        )
        import searx.search  # pylint: disable=import-outside-toplevel

        result_container = searx.search.SearchWithPlugins(
            search_query, sxng_request, sxng_request.user_plugins
        ).search()
    except SearxParameterException:
        # a malformed parameter is the CALLER's error, not a server failure
        return flask.jsonify({"error": "invalid search parameters"}), 400
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("api search error")
        return flask.jsonify({"error": "search error"}), 500
    if result_container.redirect_url:
        return flask.redirect(result_container.redirect_url)
    _score_ordered(result_container)
    if output_format == "json":
        response = flask.Response(
            webutils.get_json_response(search_query, result_container), mimetype="application/json"
        )
        response.headers["Cache-Control"] = "no-cache"
        return response
    if output_format == "csv":
        csv_stream = webutils.CSVWriter(StringIO())
        webutils.write_csv_response(csv_stream, result_container)
        csv_stream.stream.seek(0)
        response = flask.Response(csv_stream.stream.read(), mimetype="application/csv")
        csv_name = re.sub(r'[\r\n"]', "", search_query.query) or "results"
        response.headers.add("Content-Disposition", f"attachment;Filename=zjsearch_-_{csv_name}.csv")
        response.headers["Cache-Control"] = "no-cache"
        return response
    response = flask.Response(
        upstream_webapp.render(
            "opensearch_response_rss.xml", results=result_container.get_ordered_results(), q=sxng_request.form["q"]
        ),
        mimetype="text/xml",
    )
    response.headers["Cache-Control"] = "no-cache"
    return response


def api_search_view() -> t.Any:
    """``/api/v1/search`` -- the PROGRAMMATIC search: ``format=json``
    (default), ``csv`` or ``rss``.  The page lives at ``/search``; HTML is
    not a shape this route serves (404)."""
    output_format = str(sxng_request.form.get("format") or "json").lower()
    if output_format == "html":
        # the page is NOT an API shape: this route simply does not serve it
        flask.abort(404)
    return _format_response(output_format)


def search_view():  # pylint: disable=too-many-return-statements
    """``/search`` -- the UI's ONE search address (the address bar, the
    SPA router, the no-JS form, opensearch all say ``/search``): the
    streaming page -- the app shell flushes first and the engines run
    while the browser paints the boot skeleton.  Other themes keep the
    borrowed upstream page view; a no-query boot and upstream parse errors
    fall through to it too.  Non-HTML formats are not served here at all
    (404) -- the API owns them."""
    if str(sxng_request.form.get("format") or "html").lower() != "html":
        # formats belong to the API: this route serves the PAGE only
        flask.abort(404)

    if sxng_request.preferences.get_value('theme') != THEME:
        return upstream_webapp.search()
    if not sxng_request.form.get('q'):
        return upstream_webapp.search()

    # parse errors fall through to the upstream view, which answers with the
    # canonical error page for this request
    try:
        search_query, raw_text_query, _, _, selected_locale = get_search_query_from_webapp(
            sxng_request.preferences, sxng_request.form
        )
    except Exception:  # pylint: disable=broad-exception-caught
        return upstream_webapp.search()

    if sxng_request.form.get('ai') == '1' and ai_search.capability():
        # AI search mode: the agent owns the page -- no classic engine run
        streamed = ZjsearchAiModeSearch(search_query, raw_text_query, selected_locale)
        return _search_stream_response(search_query, raw_text_query, selected_locale, streamed)
    return _search_stream_response(search_query, raw_text_query, selected_locale)
