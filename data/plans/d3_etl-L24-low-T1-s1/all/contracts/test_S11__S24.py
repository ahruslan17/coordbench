def test_rates_listed_after_convert(sn, clock, h):
    d = {"steps": [{"id": "c", "op": "convert", "input": "l", "amount": "amount", "currency": "currency",
                    "at": "at", "rates": "rates", "target": "EUR"},
                   h.writer(input="c"),
                   h.csv_reader({"amount": "decimal", "currency": "str", "at": "timestamp"}, rid="l"),
                   h.csv_reader({"currency": "str", "valid_from": "timestamp", "rate": "decimal"},
                                path="rates.csv", rid="rates")]}
    res = sn.Pipeline(d, clock).run({"a.csv": "amount,currency,at\n1.00,X,2024-02-01T00:00:00Z\n",
                                     "rates.csv": "currency,valid_from,rate\nX,2024-01-01T00:00:00Z,2.0\n"})
    assert [x.step for x in res.report] == ["l", "rates", "c", "w"]
    assert res.outputs["out.csv"] == "amount,currency,at,amount_eur\n1.00,X,2024-02-01T00:00:00Z,2.00\n"
    assert h.report(res)[2] == ("c", 1, 1, 1, 0, 0)
