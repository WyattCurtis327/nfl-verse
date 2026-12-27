"""Query every chart on game-roster-form and print status, row count, and error.

Inactive is a roster-table filter. Charts on other datasets do not have that column.
"""
import json
import urllib.request

req = urllib.request.Request(
    "http://127.0.0.1:8088/api/v1/security/login",
    data=json.dumps(
        {"username": "admin", "password": "admin", "provider": "db", "refresh": True}
    ).encode(),
    headers={"Content-Type": "application/json"},
)
token = json.load(urllib.request.urlopen(req))["access_token"]
csrf = json.load(
    urllib.request.urlopen(
        urllib.request.Request(
            "http://127.0.0.1:8088/api/v1/security/csrf_token/",
            headers={"Authorization": f"Bearer {token}"},
        )
    )
)["result"]
headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json",
    "X-CSRFToken": csrf,
    "Referer": "http://127.0.0.1:8088",
}


def get(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=headers)))


def post(body):
    request = urllib.request.Request(
        "http://127.0.0.1:8088/api/v1/chart/data",
        data=json.dumps(body).encode(),
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request) as response:
            payload = json.loads(response.read().decode())
            query = payload["result"][0]
            return response.status, query.get("rowcount"), query.get("error")
    except Exception as exc:
        detail = exc.read().decode()[:240] if hasattr(exc, "read") else str(exc)
        return getattr(exc, "code", "ERR"), None, detail


def adhoc(filters):
    simple = []
    where = []
    having = []
    for item in filters or []:
        if item.get("expressionType") == "SIMPLE":
            simple.append(
                {"col": item["subject"], "op": item["operator"], "val": item["comparator"]}
            )
        elif item.get("expressionType") == "SQL":
            expr = f"({item['sqlExpression']})"
            if item.get("clause") == "HAVING":
                having.append(expr)
            else:
                where.append(expr)
    return simple, " AND ".join(where), " AND ".join(having)


def columns_and_metrics(params):
    viz = params["viz_type"]
    if viz == "table" and params.get("query_mode") == "raw":
        return list(params.get("all_columns") or []), []
    if viz == "table":
        return list(params.get("groupby") or []), list(params.get("metrics") or [])
    if viz == "bubble":
        columns = []
        for name in (params.get("entity"), params.get("series")):
            if name and name not in columns:
                columns.append(name)
        return columns, [params[key] for key in ("x", "y", "size") if params.get(key)]
    if viz == "heatmap_v2":
        columns = []
        for name in (params.get("x_axis"), params.get("groupby")):
            names = name if isinstance(name, list) else [name]
            for item in names:
                if item and item not in columns:
                    columns.append(item)
        metric = params.get("metric")
        return columns, [metric] if metric else []
    if viz == "big_number_total":
        metric = params.get("metric")
        return [], [metric] if metric else []
    columns = [params["x_axis"]] if params.get("x_axis") else []
    groupby = params.get("groupby") or []
    if isinstance(groupby, str):
        groupby = [groupby]
    for name in groupby:
        if name and name not in columns:
            columns.append(name)
    return columns, list(params.get("metrics") or [])


charts = get("http://127.0.0.1:8088/api/v1/dashboard/game-roster-form/charts")["result"]
failures = 0
for chart in charts:
    full = get(f"http://127.0.0.1:8088/api/v1/chart/{chart['id']}")["result"]
    params = json.loads(full["params"])
    dataset_id = int(str(params["datasource"]).split("__")[0])
    columns, metrics = columns_and_metrics(params)
    filters, where, having = adhoc(params.get("adhoc_filters"))
    if "is_inactive" in columns:
        filters.append({"col": "is_inactive", "op": "IN", "val": [False]})
    status, rows, error = post(
        {
            "datasource": {"id": dataset_id, "type": "table"},
            "force": True,
            "queries": [
                {
                    "filters": filters,
                    "extras": {"having": having, "where": where},
                    "columns": columns,
                    "metrics": metrics,
                    "row_limit": params.get("row_limit", 1000),
                }
            ],
            "form_data": params,
            "result_format": "json",
            "result_type": "full",
        }
    )
    if status != 200 or error:
        failures += 1
    print(full["slice_name"], status, rows, error)
print("failures", failures)
