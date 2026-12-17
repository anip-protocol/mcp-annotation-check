from mcp_annotation_check.refusal import REFUSAL_KEY, refusal_of


def test_refusal_of():
    obj = {"code": "x"}
    assert refusal_of(True, {REFUSAL_KEY: obj}) == obj
    assert refusal_of(False, {REFUSAL_KEY: obj}) is None
    assert refusal_of(True, {REFUSAL_KEY: "nope"}) is None
    assert refusal_of(True, {}) is None
    assert refusal_of(True, None) is None
