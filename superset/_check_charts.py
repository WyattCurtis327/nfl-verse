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
headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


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
        return exc.code, None, exc.read().decode()[:240]


charts = get("http://127.0.0.1:8088/api/v1/dashboard/nfl-teams/charts")["result"]
dataset = get("http://127.0.0.1:8088/api/v1/dataset/5")["result"]
print("sem_team_week", [column["column_name"] for column in dataset["columns"]])
for chart in charts:
    full = get(f"http://127.0.0.1:8088/api/v1/chart/{chart['id']}")["result"]
    params = json.loads(full["params"])
    dataset_id = int(str(params["datasource"]).split("__")[0])
    groupby = params.get("groupby") or []
    if isinstance(groupby, str):
        groupby = [groupby]
    columns = []
    for name in ([params.get("x_axis")] if params.get("x_axis") else []) + groupby:
        if name and name not in columns:
            columns.append(name)
    metrics = params.get("metrics") or ([params["metric"]] if params.get("metric") else [])
    status, rows, error = post(
        {
            "datasource": {"id": dataset_id, "type": "table"},
            "force": True,
            "queries": [
                {
                    "filters": [{"col": "season", "op": "IN", "val": [2026]}],
                    "extras": {"having": "", "where": ""},
                    "columns": columns,
                    "series_columns": groupby,
                    "metrics": metrics,
                    "row_limit": params.get("row_limit", 1000),
                }
            ],
            "form_data": params,
            "result_format": "json",
            "result_type": "full",
        }
    )
    print(full["slice_name"], status, rows, error)
