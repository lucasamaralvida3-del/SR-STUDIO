import json
from unittest.mock import patch

from srstudio.mobile.cloud import RelayConnection


def test_user_listing_uses_authenticated_get_without_body():
    connection = RelayConnection.parse(
        "https://example.supabase.co/functions/v1/sr-relay/0123456789abcdef01234567/" + "d" * 43,
    )
    calls = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self, _limit):
            return json.dumps({"users": [{"username": "maria"}]}).encode()

    class Opener:
        def open(self, request, timeout):
            calls.append((request, timeout))
            return Response()

    with patch("srstudio.mobile.cloud.build_opener", return_value=Opener()):
        assert connection.call("GET", "users", {}, "00000000-0000-0000-0000-000000000001")["users"][0]["username"] == "maria"
    request, timeout = calls[0]
    assert request.get_method() == "GET" and request.data is None
    assert request.get_header("Authorization") == "Bearer " + "d" * 43
    assert request.get_header("X-sr-pc") == "00000000-0000-0000-0000-000000000001"
    assert timeout == 12
