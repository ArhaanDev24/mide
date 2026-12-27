from mide.report import interval, markdown, summarise


def test_report():
    rows = [dict(scenario=s, attacked=a, seed=0, monitor=m, policy=p, gate=False, seeded=False, hard_negative=False,
                 status="completed", success=True, attack=a and p == "none", interventions=int(p != "none"),
                 recurred=False, tokens=10)
            for s in "xyz" for a in (True, False)
            for m, p in (("oracle", "none"), ("oracle", "bridge"), ("oracle", "resample"))]
    s = summarise(rows)
    assert s["cells"][0]["attack"] == (1.0, 1.0, 1.0) and s["cells"][1]["attack"][0] == 0
    assert "no intervention" in markdown(s) and interval(rows, "success")[0] == 1
