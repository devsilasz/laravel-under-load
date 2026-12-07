"""Check the HTTP contract; this script does not produce performance metrics."""
import argparse
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ERRORS = {
    400: ("bad_request", "Requisição inválida."),
    404: ("not_found", "Recurso não encontrado."),
    405: ("method_not_allowed", "Método não permitido."),
    413: ("payload_too_large", "Corpo muito grande."),
    415: ("unsupported_media_type", "Use application/json."),
    422: ("validation_error", "Dados inválidos."),
}

def request(base, path, method="GET", body=None, content_type="application/json"):
    data = body.encode("utf-8") if isinstance(body, str) else body
    req = Request(base + path, data=data, method=method,
                  headers={"Accept": "application/json", "Content-Type": content_type})
    try:
        response = urlopen(req, timeout=30)
    except HTTPError as error:
        response = error
    with response:
        content = response.read()
        assert "application/json" in response.headers.get("Content-Type", ""), (path, response.status, content[:300])
        return response.status, json.loads(content)

def verify(base, database=True):
    records = []
    def expect(path, status, expected=None, method="GET", body=None, content_type="application/json"):
        actual_status, actual = request(base, path, method, body, content_type)
        assert actual_status == status, (method, path, status, actual_status, actual)
        if status in ERRORS:
            code, message = ERRORS[status]
            expected = {"error": {"code": code, "message": message}}
        if expected is not None:
            assert actual == expected, (method, path, expected, actual)
        records.append({"method": method, "path": path, "status": actual_status, "body": actual})
        return actual

    expect("/health", 200, {"status": "ok"})
    for limit, count, checksum in [(1, 0, 0), (2, 1, 2), (10, 4, 17), (100, 25, 1060), (50000, 5133, 121013308)]:
        expect(f"/cpu?limit={limit}", 200, {"limit": limit, "count": count, "checksum": checksum})
    for query in ["limit=0", "limit=-1", "limit=100001", "limit=1.5", "limit=01",
                  "limit=1e3", "limit=+10", "limit=", "limit=10&limit=20", "limit[]=10", "other=1"]:
        expect("/cpu?" + query, 422)
    for query in ["page=0", "per_page=101", "page=1000001", "page=-1", "page=x",
                  "page=1&page=2", "per_page=", "page[]=1", "unknown=1"]:
        expect("/posts?" + query, 422)
    for id_value in ["0", "-1", "abc", "1.5", "0001", "1000000000", "1%20OR%201=1"]:
        expect("/posts/" + id_value, 404)
    expect("/missing", 404)
    expect("/health", 405, method="POST", body="{}")
    expect("/posts", 405, method="DELETE")
    for body in ["{", "", '{"title":', b'{"title":"\xff","body":"x"}']:
        expect("/posts", 400, method="POST", body=body)
    for value in [None, [], "text", 42, {}, {"title": "ok"}, {"title": 1, "body": "x"},
                  {"title": "", "body": "x"}, {"title": "ok", "body": False},
                  {"title": "x" * 201, "body": "x"}, {"title": "á" * 101, "body": "x"},
                  {"title": "ok", "body": "x" * 10001}, {"title": "x\u0000", "body": "x"},
                  {"title": "ok", "body": "x", "extra": 1}]:
        expect("/posts", 422, method="POST", body=json.dumps(value, ensure_ascii=False))
    expect("/posts", 415, method="POST", body="title=x&body=y", content_type="application/x-www-form-urlencoded")
    expect("/posts", 413, method="POST", body=json.dumps({"title": "x", "body": "x" * 70000}))
    expect("/posts", 413, method="POST", body="{" + "x" * 70000)
    expect("/posts", 422, method="POST", body='{"title":1e400,"body":"x"}')
    if database:
        def seed(n):
            return {"id": n, "title": f"Post {n}", "body": f"Conteúdo inicial da publicação {n}."}
        expect("/posts", 200, {"data": [seed(n) for n in range(1, 21)],
                              "meta": {"page": 1, "per_page": 20, "total": 10000}})
        expect("/posts?page=2&per_page=3", 200, {"data": [seed(n) for n in range(4, 7)],
                                               "meta": {"page": 2, "per_page": 3, "total": 10000}})
        expect("/posts?page=1000000", 200, {"data": [], "meta": {"page": 1000000, "per_page": 20, "total": 10000}})
        expect("/posts/1", 200, {"data": seed(1)})
        expect("/posts/10000", 200, {"data": seed(10000)})
        expect("/posts/999999999", 404)
        for index, payload in enumerate([
            {"title": " Publicação com espaços ", "body": "Ação 🦀"},
            {"title": "á" * 100, "body": "x" * 10000},
            {"title": "'); DROP TABLE posts; --", "body": "Parâmetro SQL"},
        ], 10001):
            expected = {"data": {"id": index, **payload}}
            expect("/posts", 201, expected, "POST", json.dumps(payload, ensure_ascii=False))
            expect(f"/posts/{index}", 200, expected)
        result = expect("/posts?per_page=1", 200)
        assert result["meta"]["total"] == 10003
    return records

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--no-db", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    records = verify(args.base, not args.no_db)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(records)} HTTP contract checks passed at {args.base}.")
