"""Writes the Grafana dashboards next to dsd-overview.json: python infra/observability/grafana/make_dashboards.py

One file per dashboard, provisioned from grafana/dashboards/ into the "Dead Stock Doctor" folder. Edit here, not in the
JSON, and run again. Every query reads metrics or logs the services already export (no new instrumentation).
"""
import json
from pathlib import Path

OUT = Path(__file__).parent / "dashboards"
PROM = {"type": "prometheus", "uid": "prometheus"}
LOKI = {"type": "loki", "uid": "loki"}
LINKS = [{"title": "Dead Stock Doctor", "type": "dashboards", "tags": ["dsd"], "asDropdown": True, "includeVars": False,
          "keepTime": True}]


class Board:
    def __init__(self):
        self.panels, self.x, self.y, self.row_h = [], 0, 0, 0

    def add(self, panel: dict, w: int, h: int) -> None:
        if self.x + w > 24:
            self.x, self.y, self.row_h = 0, self.y + self.row_h, 0
        panel |= {"id": len(self.panels) + 1, "gridPos": {"x": self.x, "y": self.y, "w": w, "h": h}}
        self.panels.append(panel)
        self.x, self.row_h = self.x + w, max(self.row_h, h)

    def row(self, title: str) -> None:
        if self.x:
            self.x, self.y, self.row_h = 0, self.y + self.row_h, 0
        self.add({"type": "row", "title": title, "collapsed": False, "panels": []}, 24, 1)
        self.x, self.y, self.row_h = 0, self.y + 1, 0


def targets(ds, exprs):
    out = []
    for i, e in enumerate(exprs):
        expr, legend = e if isinstance(e, tuple) else (e, "")
        t = {"refId": chr(65 + i), "datasource": ds, "expr": expr, "legendFormat": legend}
        if ds is LOKI:
            t["queryType"] = "range"
        out.append(t)
    return out


def ts(title, exprs, unit="short", ds=PROM, desc="", stack=False, bars=False, minimum=None):
    custom = {"lineWidth": 2, "fillOpacity": 12, "showPoints": "never", "spanNulls": True}
    if stack:
        custom["stacking"] = {"mode": "normal"}
    if bars:
        custom |= {"drawStyle": "bars", "fillOpacity": 70}
    defaults = {"unit": unit, "custom": custom}
    if minimum is not None:
        defaults["min"] = minimum
    return {"type": "timeseries", "title": title, "description": desc, "datasource": ds,
            "targets": targets(ds, exprs), "fieldConfig": {"defaults": defaults, "overrides": []},
            "options": {"legend": {"displayMode": "table", "placement": "right", "calcs": ["lastNotNull", "max"]},
                        "tooltip": {"mode": "multi", "sort": "desc"}}}


def stat(title, exprs, unit="short", ds=PROM, desc="", thresholds=None, mappings=None, color="value", decimals=None):
    steps = thresholds or [{"color": "green", "value": None}]
    defaults = {"unit": unit, "thresholds": {"mode": "absolute", "steps": steps}, "mappings": mappings or []}
    if decimals is not None:
        defaults["decimals"] = decimals
    return {"type": "stat", "title": title, "description": desc, "datasource": ds, "targets": targets(ds, exprs),
            "fieldConfig": {"defaults": defaults, "overrides": []},
            "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                        "colorMode": color, "graphMode": "none", "textMode": "auto", "justifyMode": "center"}}


def bars(title, exprs, unit="short", ds=PROM, desc="", horizontal=True):
    return {"type": "bargauge", "title": title, "description": desc, "datasource": ds,
            "targets": [t | {"instant": True} for t in targets(ds, exprs)],
            "fieldConfig": {"defaults": {"unit": unit, "min": 0, "color": {"mode": "palette-classic"}}, "overrides": []},
            "options": {"orientation": "horizontal" if horizontal else "vertical", "displayMode": "gradient",
                        "showUnfilled": True, "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}}}


def table(title, expr, value_name, unit="short", desc=""):
    return {"type": "table", "title": title, "description": desc, "datasource": PROM,
            "targets": [{"refId": "A", "datasource": PROM, "expr": expr, "instant": True, "format": "table"}],
            "transformations": [{"id": "organize", "options": {
                "excludeByName": {"Time": True, "__name__": True, "job": True, "instance": True},
                "renameByName": {"Value": value_name}}},
                {"id": "sortBy", "options": {"sort": [{"field": value_name, "desc": True}]}}],
            "fieldConfig": {"defaults": {"unit": unit}, "overrides": [
                {"matcher": {"id": "byName", "options": value_name},
                 "properties": [{"id": "custom.cellOptions", "value": {"type": "gauge", "mode": "basic"}}]}]},
            "options": {"showHeader": True}}


def logs(title, expr, desc=""):
    return {"type": "logs", "title": title, "description": desc, "datasource": LOKI,
            "targets": [{"refId": "A", "datasource": LOKI, "expr": expr, "queryType": "range"}],
            "options": {"showTime": True, "wrapLogMessage": True, "sortOrder": "Descending", "enableLogDetails": True,
                        "prettifyLogMessage": False, "dedupStrategy": "none"}}


def text(content):
    return {"type": "text", "title": "", "options": {"mode": "markdown", "content": content}, "transparent": True}


def var_query(name, label, ds, query, multi=True):
    # Loki refuses a selector that matches an empty value, so "All" is ".+" there.
    return {"name": name, "label": label, "type": "query", "datasource": ds, "query": query, "refresh": 2,
            "includeAll": True, "multi": multi, "allValue": ".+" if ds is LOKI else ".*", "current": {"text": "All", "value": "$__all"},
            "sort": 1}


def save(uid, title, board, description, variables=(), time_from="now-6h", refresh="30s"):
    doc = {"uid": uid, "title": title, "description": description, "tags": ["dsd"], "timezone": "browser",
           "schemaVersion": 39, "version": 1, "editable": True, "graphTooltip": 1, "refresh": refresh,
           "time": {"from": time_from, "to": "now"}, "links": LINKS, "panels": board.panels,
           "templating": {"list": list(variables)}, "annotations": {"list": []}}
    (OUT / f"{uid}.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{uid}.json: {len(board.panels)} panels")


RED, AMBER, GREEN = "red", "orange", "green"
UP_MAP = [{"type": "value", "options": {"0": {"text": "DOWN", "color": RED}, "1": {"text": "UP", "color": GREEN}}}]
SVC = 'service=~"$service"'
RATE = "[$__rate_interval]"


def services():
    b = Board()
    b.add(text("Every FastAPI service exports request counts and latencies. **context** is DOWN unless the "
               "`live` profile runs (it is optional, D62)."), 24, 2)
    b.row("Health")
    b.add(stat("Targets up", ['count(up{job="dsd"} == 1)'], desc="Services Prometheus can scrape."), 4, 4)
    b.add(stat("Targets down", ['count(up{job="dsd"} == 0) or vector(0)'],
               thresholds=[{"color": GREEN, "value": None}, {"color": AMBER, "value": 1}]), 4, 4)
    b.add(stat("Requests / s", [f"sum(rate(http_requests_total{{{SVC}}}{RATE}))"], unit="reqps", decimals=2), 4, 4)
    b.add(stat("Server errors (5xx) in range", [f'sum(increase(http_requests_total{{status="5xx",{SVC}}}[$__range])) or vector(0)'],
               thresholds=[{"color": GREEN, "value": None}, {"color": RED, "value": 1}], decimals=0), 4, 4)
    b.add(stat("p95 latency, all", [f"histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{{{SVC}}}[5m])))"],
               unit="s", thresholds=[{"color": GREEN, "value": None}, {"color": AMBER, "value": 1}, {"color": RED, "value": 5}]), 4, 4)
    b.add(stat("Client errors (4xx) in range", [f'sum(increase(http_requests_total{{status="4xx",{SVC}}}[$__range])) or vector(0)'],
               thresholds=[{"color": GREEN, "value": None}, {"color": AMBER, "value": 20}], decimals=0), 4, 4)
    b.add({**stat("Each service", ['max by (instance) (up{job="dsd"})'], mappings=UP_MAP, color="background",
                  thresholds=[{"color": RED, "value": None}, {"color": GREEN, "value": 1}]),
           "targets": [{"refId": "A", "datasource": PROM, "expr": 'max by (instance) (up{job="dsd"})',
                        "legendFormat": "{{instance}}"}]}, 24, 5)
    b.row("Traffic and errors")
    b.add(ts("Requests per second by service", [(f"sum by (service) (rate(http_requests_total{{{SVC}}}{RATE}))", "{{service}}")],
             unit="reqps", stack=True), 12, 8)
    b.add(ts("Requests per second by status", [(f"sum by (status) (rate(http_requests_total{{{SVC}}}{RATE}))", "{{status}}")],
             unit="reqps", stack=True), 12, 8)
    b.add(ts("Error share by service (4xx + 5xx)", [(
        f'sum by (service) (rate(http_requests_total{{status=~"4xx|5xx",{SVC}}}[5m])) / sum by (service) (rate(http_requests_total{{{SVC}}}[5m]))',
        "{{service}}")], unit="percentunit", minimum=0), 12, 8)
    b.add(bars("Requests in range by service", [(f"sum by (service) (increase(http_requests_total{{{SVC}}}[$__range]))", "{{service}}")]), 12, 8)
    b.row("Latency")
    for q in ("0.5", "0.95", "0.99"):
        b.add(ts(f"p{int(float(q) * 100)} latency by service", [(
            f"histogram_quantile({q}, sum by (service, le) (rate(http_request_duration_seconds_bucket{{{SVC}}}[5m])))",
            "{{service}}")], unit="s"), 8, 8)
    b.row("Endpoints")
    b.add(table("Busiest endpoints in range",
                f'topk(20, sum by (service, method, handler) (increase(http_requests_total{{{SVC}}}[$__range])) > 0)',
                "Requests"), 12, 10)
    b.add(table("Slowest endpoints (p95 over the range)",
                f"topk(20, histogram_quantile(0.95, sum by (service, handler, le) (rate(http_request_duration_seconds_bucket{{{SVC}}}[$__range]))) > 0)",
                "p95", unit="s"), 12, 10)
    save("dsd-services", "Dead Stock Doctor - services and APIs", b, "Health, traffic, errors and latency of every service.",
         [var_query("service", "Service", PROM, "label_values(http_requests_total, service)")])


def ai():
    b = Board()
    b.add(text("Model calls from every agent. **fallback** means the model failed and rules answered; the agents never "
               "stop because of a model. Traces of each call are in Langfuse."), 24, 2)
    b.row("Model calls")
    b.add(stat("Model calls in range", ["sum(increase(dsd_llm_calls_total[$__range]))"], decimals=0), 6, 4)
    b.add(stat("Answered by the model", ['sum(increase(dsd_llm_calls_total{outcome="ok"}[$__range])) / sum(increase(dsd_llm_calls_total[$__range]))'],
               unit="percentunit", thresholds=[{"color": RED, "value": None}, {"color": AMBER, "value": 0.8}, {"color": GREEN, "value": 0.95}]), 6, 4)
    b.add(stat("Fell back to rules", ['sum(increase(dsd_llm_calls_total{outcome!="ok"}[$__range])) or vector(0)'],
               thresholds=[{"color": GREEN, "value": None}, {"color": AMBER, "value": 1}], decimals=0), 6, 4)
    b.add(stat("Agents calling a model", ["count(count by (service) (dsd_llm_calls_total))"]), 6, 4)
    b.add(ts("Model calls per minute by component", [("sum by (component) (rate(dsd_llm_calls_total[5m])) * 60", "{{component}}")],
             stack=True), 12, 8)
    b.add(bars("Calls in range by component and outcome",
               [("sum by (component, outcome) (increase(dsd_llm_calls_total[$__range]))", "{{component}} ({{outcome}})")]), 12, 8)
    b.add(ts("Fallback share by component", [(
        '(sum by (component) (rate(dsd_llm_calls_total{outcome!="ok"}[15m])) or 0 * sum by (component) (rate(dsd_llm_calls_total[15m]))) / sum by (component) (rate(dsd_llm_calls_total[15m]))',
        "{{component}}")], unit="percentunit", minimum=0), 24, 7)
    b.row("Agent services")
    agents = 'service=~"pricing_agent|bundle_agent|loyalty_agent|b2b_agent|learning|memory"'
    b.add(ts("Agent requests per second", [(f"sum by (service) (rate(http_requests_total{{{agents}}}{RATE}))", "{{service}}")],
             unit="reqps"), 12, 8)
    b.add(ts("Agent p95 latency (includes the model)", [(
        f"histogram_quantile(0.95, sum by (service, le) (rate(http_request_duration_seconds_bucket{{{agents}}}[5m])))",
        "{{service}}")], unit="s"), 12, 8)
    b.add(logs("Agent warnings and errors", '{service=~"pricing_agent|bundle_agent|loyalty_agent|b2b_agent|learning|memory|orchestrator"} | level=~"WARNING|ERROR"'), 24, 10)
    save("dsd-ai", "Dead Stock Doctor - AI and agents", b, "Model calls, fallbacks and agent latency.")


GIVE_WAY = r'regexp "give way (?P<give_way>[0-9.]+) \\((?P<decided_by>[a-z]+)\\)"'
H = 'service="storefront"'


def b2b():
    b = Board()
    b.add(text("The business portal (D55) with the B2B agent bargaining (D69) and offering at-risk stock (D70), and "
               "the cafe partners the agent writes to. Counts come from request metrics and agent logs."), 24, 2)
    b.row("Business portal, in range")
    counts = [
        ("Bargains started", f'sum(increase(http_requests_total{{{H},handler="/business/deals",method="POST",status="2xx"}}[$__range]))'),
        ("Offers made by businesses", f'sum(increase(http_requests_total{{{H},handler="/business/deals/{{deal_id}}/offers",status="2xx"}}[$__range]))'),
        ("Prices taken", f'sum(increase(http_requests_total{{{H},handler="/business/deals/{{deal_id}}/accept",status="2xx"}}[$__range]))'),
        ("Business orders placed", f'sum(increase(http_requests_total{{{H},handler="/business/orders",method="POST",status="2xx"}}[$__range]))'),
        ("Agent offer lists shown", f'sum(increase(http_requests_total{{{H},handler="/business/offers",status="2xx"}}[$__range]))'),
        ("Refused (409)", f'sum(increase(http_requests_total{{{H},handler=~"/business/.*",status="4xx"}}[$__range]))'),
    ]
    for title, expr in counts:
        b.add(stat(title, [f"round({expr}) or vector(0)"], decimals=0), 4, 4)
    b.add(ts("Business portal requests per minute", [(
        f'sum by (handler) (rate(http_requests_total{{{H},handler=~"/business/.*"}}[5m])) * 60', "{{handler}}")]), 12, 8)
    b.add(ts("Time to answer an offer (p95), with the agent and the wording model", [
        (f'histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{{{H},handler="/business/deals/{{deal_id}}/offers"}}[5m])))', "storefront: answer an offer"),
        ('histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{service="b2b_agent",handler="/bargain/turn"}[5m])))', "agent: /bargain/turn"),
        ('histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{service="b2b_agent",handler="/offers/pick"}[5m])))', "agent: /offers/pick"),
    ], unit="s"), 12, 8)
    b.row("The B2B agent's decisions")
    b.add(bars("Bargain turns by who decided", [(
        f'sum by (decided_by) (count_over_time({{service="b2b_agent"}} |= "give way" | {GIVE_WAY} [$__range]))', "{{decided_by}}")],
        ds=LOKI, desc="agent: the model chose; rules: the model was off or failed and the fixed schedule answered."), 8, 8)
    b.add(ts("How far the store gave way (share of the room to the limit)", [(
        f'avg by (decided_by) (avg_over_time({{service="b2b_agent"}} |= "give way" | {GIVE_WAY} | unwrap give_way [$__interval]))',
        "{{decided_by}}")], ds=LOKI, unit="percentunit", bars=True, minimum=0,
        desc="0 = the store held its price, 1 = it went down to its limit. The old fixed schedule was 0.4, 0.7, 0.9, 1.0."), 16, 8)
    b.add(logs("Offers picked and bargain turns", '{service="b2b_agent"} |~ "offers for a|give way"'), 24, 9)
    b.row("Cafe partners (agent outreach)")
    b.add(bars("B2B deals proposed in range, by tier", [(
        'sum by (tier) (increase(dsd_proposals_total{action="b2b_deal"}[$__range]))', "{{tier}}")]), 8, 7)
    b.add(ts("Cafe replies received per hour", [(
        'sum(rate(dsd_events_consumed_total{type="b2b.reply.received"}[15m])) * 3600', "replies")]), 16, 7)
    save("dsd-b2b", "Dead Stock Doctor - business portal and B2B agent", b,
         "Bargains, agent offers and decisions, and cafe outreach.")


DAYS = 'sim_day=~"[1-9]|10"'


def learning():
    b = Board()
    b.add(text("Regret is money left on the table against the best price in hindsight (lower is better). Totals use "
               "days 1-10, which both runs have. Lessons come from the nightly critic; pinned lessons are kept by a manager."), 24, 2)
    b.row("Learning on vs off")
    b.add(stat("Regret, learning off (days 1-10)", [f'sum(max by (sim_day) (dsd_regret_per_day{{learning="off",{DAYS}}}))'],
               unit="currencyINR", decimals=0), 6, 4)
    b.add(stat("Regret, learning on (days 1-10)", [f'sum(max by (sim_day) (dsd_regret_per_day{{learning="on",{DAYS}}}))'],
               unit="currencyINR", decimals=0), 6, 4)
    b.add(stat("Change with learning", [
        f'(sum(max by (sim_day) (dsd_regret_per_day{{learning="on",{DAYS}}})) - sum(max by (sim_day) (dsd_regret_per_day{{learning="off",{DAYS}}}))) / sum(max by (sim_day) (dsd_regret_per_day{{learning="off",{DAYS}}}))'],
        unit="percentunit", thresholds=[{"color": GREEN, "value": None}, {"color": RED, "value": 0}]), 6, 4)
    b.add(stat("Lessons in use", ['sum(max by (status) (dsd_lessons{status=~"active|pinned"}))'], decimals=0), 6, 4)
    b.add(bars("Regret per simulated day (Rs)", [("max by (sim_day, learning) (dsd_regret_per_day)", "day {{sim_day}} - learning {{learning}}")],
               unit="currencyINR", horizontal=False), 16, 9)
    b.add(bars("Lessons by status", [("max by (status) (dsd_lessons)", "{{status}}")]), 8, 9)
    b.row("Decisions")
    b.add(ts("Proposals per hour by action", [("sum by (action) (rate(dsd_proposals_total[15m])) * 3600", "{{action}}")], stack=True), 12, 8)
    b.add(bars("Proposals in range by tier", [("sum by (tier) (increase(dsd_proposals_total[$__range]))", "{{tier}}")],
               desc="auto: applied by code; manager: waits for approval; hold: kept back."), 6, 8)
    b.add(bars("Orchestrator runs in range", [("sum by (outcome) (increase(dsd_orchestrator_runs_total[$__range]))", "{{outcome}}")]), 6, 8)
    b.row("Event pipeline (Redis Streams)")
    b.add(ts("Events published per second, by type", [("sum by (type) (rate(dsd_events_published_total[5m]))", "{{type}}")], stack=True), 12, 8)
    b.add(ts("Events consumed per second, by consumer", [("sum by (service) (rate(dsd_events_consumed_total[5m]))", "{{service}}")], stack=True), 12, 8)
    b.add(table("Events in range by type and service",
                "sum by (type, service) (increase(dsd_events_published_total[$__range])) > 0", "Published"), 12, 8)
    b.add(table("Events consumed in range by type and service",
                "sum by (type, service) (increase(dsd_events_consumed_total[$__range])) > 0", "Consumed"), 12, 8)
    save("dsd-learning", "Dead Stock Doctor - learning and decisions", b, "Regret, lessons, proposals and events.",
         time_from="now-24h")


def logs_board():
    b = Board()
    sel = '{service=~"$service", level=~"$level"} |= "$search"'
    b.add(ts("Log lines per minute by level", [(f'sum by (level) (count_over_time({sel} [1m]))', "{{level}}")], ds=LOKI,
             bars=True, stack=True), 16, 7)
    b.add(bars("Warnings and errors in range by service", [(
        'sum by (service) (count_over_time({service=~"$service", level=~"WARNING|ERROR"} [$__range]))', "{{service}}")], ds=LOKI), 8, 7)
    b.add(logs("Logs", sel), 24, 18)
    level = {"name": "level", "label": "Level", "type": "custom", "query": "INFO,WARNING,ERROR,DEBUG", "includeAll": True,
             "multi": True, "allValue": ".*", "current": {"text": "All", "value": "$__all"},
             "options": []}
    search = {"name": "search", "label": "Contains", "type": "textbox", "query": "", "current": {"text": "", "value": ""}}
    save("dsd-logs", "Dead Stock Doctor - logs", b, "Search every container's logs (Loki).",
         [var_query("service", "Service", LOKI, "label_values(service)"), level, search], time_from="now-1h", refresh="10s")


if __name__ == "__main__":
    services()
    ai()
    b2b()
    learning()
    logs_board()
