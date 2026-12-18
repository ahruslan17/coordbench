RATES = "currency,valid_from,rate\nX,2024-01-01T00:00:00Z,2.0\nX,2024-01-01T00:00:00Z,4.0\nY,2024-06-01T00:00:00Z,\n"


def _def(h):
    return {"steps": [h.csv_reader({"amount": "decimal", "currency": "str", "at": "timestamp"}, rid="l"),
                      h.csv_reader({"currency": "str", "valid_from": "timestamp", "rate": "decimal"},
                                   path="rates.csv", rid="rates"),
                      {"id": "c", "op": "convert", "input": "l", "amount": "amount", "currency": "currency",
                       "at": "at", "rates": "rates", "target": "EUR"},
                      h.writer()], "max_reject_ratio": 1.0}


def test_convert_ties_target_and_null_rate(sn, clock, h):
    data = {"a.csv": "amount,currency,at\n1.005,X,2024-02-01T00:00:00Z\n3.333,EUR,2024-02-01T00:00:00Z\n"
                     "1.00,Y,2024-07-01T00:00:00Z\n1.00,,2024-07-01T00:00:00Z\n", "rates.csv": RATES}
    res = sn.Pipeline(_def(h), clock).run(data)
    assert res.outputs["out.csv"] == ("amount,currency,at,amount_eur\n1.005,X,2024-02-01T00:00:00Z,4.02\n"
                                      "3.333,EUR,2024-02-01T00:00:00Z,3.33\n")
    assert h.rejects(res) == [("c", "a.csv", 4, "NO_RATE"), ("c", "a.csv", 5, "NO_RATE")]
    assert h.report(res)[2] == ("c", 4, 2, 2, 0, 2)


def test_convert_unknown_rates_step(sn, clock, h):
    d = _def(h)
    d["steps"][2]["rates"] = "nope"
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["UNKNOWN_STEP"]
