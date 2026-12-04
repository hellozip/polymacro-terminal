"""Download as wind_client.py. Requires only Python 3.9+ and a site employee token."""

import argparse
import json
import os
import time
import uuid
from datetime import date, datetime
from functools import partialmethod
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class WindJobError(RuntimeError):
    def __init__(self, task):
        self.task = task
        super().__init__(f"{task['id']}: {task['status']} {task.get('error', '')}")


def _json_value(value):
    if isinstance(value, datetime):
        return value.replace(tzinfo=None).isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"Wind 请求不支持 {type(value).__name__}")


def _dataframe(result):
    import pandas as pd

    codes, fields, times = result["codes"], result["fields"], result["times"]
    frame = pd.DataFrame(result["data"]).T
    # WindData matrices have fields (or multiple codes for time series) along axis 0.
    series = len(times) > 1 and len(times) == len(frame)
    columns = codes if series and len(codes) > 1 and len(fields) == 1 else fields
    if len(columns) == frame.shape[1]:
        frame.columns = columns
    if series:
        frame.index = pd.to_datetime(times)
    elif len(codes) == len(frame):
        frame.index = codes
    return 0, frame.infer_objects()


class WindClient:
    def __init__(self, site=None, token=None):
        site = site or os.environ.get("WIND_SITE_URL", "")
        parsed = urlsplit(site)
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or parsed.username
            or parsed.password
        ):
            raise ValueError("WIND_SITE_URL 必须是 HTTPS 站点地址")
        self.opener = build_opener(_NoRedirect())
        self.base = site.rstrip("/") + "/api/v1/wind/"
        self.token = token or os.environ["WIND_EMPLOYEE_TOKEN"]

    def _request(self, route, data=None, key=None):
        headers = {"Authorization": "Bearer " + self.token}
        if key:
            headers["Idempotency-Key"] = key
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = Request(
            self.base + route,
            headers=headers,
            data=json.dumps(data, default=_json_value, allow_nan=False).encode()
            if data is not None
            else None,
        )
        try:
            with self.opener.open(req, timeout=12) as reply:
                return json.load(reply)
        except HTTPError as err:
            try:
                detail = json.load(err)
            except (ValueError, OSError):
                detail = {"error": err.reason}
            raise RuntimeError(f"HTTP {err.code}: {detail}") from None

    def capabilities(self):
        return self._request("capabilities/")

    def submit(self, method, *, key=None, **parameters):
        key = key or str(uuid.uuid4())
        for attempt in range(2):
            try:
                return self._request("jobs/", dict(parameters, method=method), key)[
                    "id"
                ]
            except (URLError, TimeoutError):
                if attempt:
                    raise ConnectionError(
                        f"提交结果待确认，请使用同一 key 重试：{key}"
                    ) from None
                time.sleep(1)

    def get(self, job_id):
        return self._request(f"jobs/{uuid.UUID(str(job_id))}/")

    def wait(self, job_id, timeout=120):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            try:
                task = self.get(job_id)
            except (URLError, TimeoutError):
                time.sleep(1)
                continue
            if task["status"] == "done":
                return task["result"]
            if task["status"] not in ("queued", "running"):
                raise WindJobError(task)
            time.sleep(1)
        raise TimeoutError(
            f"等待超时，任务编号 {job_id}，可用 client.get() 或 client.wait() 继续查询"
        )

    def submit_native(self, method, *args, key=None, **kwargs):
        return self.submit(method, key=key, args=list(args), kwargs=kwargs)

    def query(self, method, *args, **kwargs):
        usedf = kwargs.pop("usedf", False)
        if not isinstance(usedf, bool):
            raise TypeError("usedf 须为布尔值")
        if usedf:
            import pandas as pd
        job = self.submit_native(method, *args, **kwargs)
        try:
            result = self.wait(job)
        except WindJobError as error:
            code = str(error.task.get("error", ""))
            if usedf and code.lstrip("-").isdigit():
                return int(code), pd.DataFrame()
            raise
        return _dataframe(result) if usedf else result

    wsd = partialmethod(query, "wsd")
    wss = partialmethod(query, "wss")
    wsq = partialmethod(query, "wsq")
    wsi = partialmethod(query, "wsi")
    wst = partialmethod(query, "wst")
    wset = partialmethod(query, "wset")
    wses = partialmethod(query, "wses")
    wsee = partialmethod(query, "wsee")
    wsed = partialmethod(query, "wsed")
    edb = partialmethod(query, "edb")
    htocode = partialmethod(query, "htocode")
    wnd = partialmethod(query, "wnd")
    wnq = partialmethod(query, "wnq")
    wnc = partialmethod(query, "wnc")
    wai = partialmethod(query, "wai")
    tdays = partialmethod(query, "tdays")
    tdaysoffset = partialmethod(query, "tdaysoffset")
    tdayscount = partialmethod(query, "tdayscount")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", help="继续等待已有任务")
    args = parser.parse_args()
    client = WindClient()
    print(
        json.dumps(
            client.wait(args.job)
            if args.job
            else client.wsd(["CF701.CZC"], ["close"], "2026-12-01", "2026-12-01"),
            ensure_ascii=False,
            indent=2,
        )
    )
