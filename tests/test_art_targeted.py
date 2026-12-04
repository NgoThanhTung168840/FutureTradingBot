from bottrading.art_targeted import HOUR, WINDOWS, hourly_metrics, ms


def test_loader_archive_half_open_and_source_order(tmp_path):
    import csv
    import gzip
    import json
    from bottrading.art_targeted import load_window
    from bottrading.collect import FIELDS
    start,end=map(ms,WINDOWS["AIAUSDT"])
    root=tmp_path
    folder=root/"normalized"/"aggTrades"/"AIAUSDT"
    folder.mkdir(parents=True)
    samples={"2026-12-02":[(10,start-1),(11,start)],
             "2026-12-03":[(12,start+24*HOUR)],
             "2026-12-04":[(13,end-1),(14,end)]}
    with (root/"manifest.jsonl").open("w") as manifest:
        for day,pairs in samples.items():
            with gzip.open(folder/(day+".csv.gz"),"wt",newline="") as out:
                writer=csv.DictWriter(out,fieldnames=FIELDS);writer.writeheader()
                for event_id,t in pairs:
                    writer.writerow({"sequence":event_id,"event_id":event_id,
                                     "first_trade_id":event_id,"last_trade_id":event_id,
                                     "timestamp_raw":t,"timestamp_unit":"ms", "timestamp_ms":t,
                                     "price":1.0,"quantity":2,"quote_quantity":2,
                                     "is_buyer_maker":False})
            manifest.write(json.dumps({"symbol":"AIAUSDT","date":day,"status":"ok",
                                       "sha256_actual":"x","sha256_expected":"x",
                                       "quality":{"duplicate_ids":0,"nonmonotone_timestamps":0}})+"\n")
    times,prices,coverage=load_window(root,"AIAUSDT",.00001)
    assert list(times)==[start,start+24*HOUR,end-1]
    assert list(prices)==[1.0]*3
    assert coverage["rows_in_window"]==3
    assert coverage["included_rows_by_utc_day"]=={"2026-12-02":1,"2026-12-03":1,"2026-12-04":1}
    assert coverage["aggregate_id_gaps"]==0


def test_windows_exact_and_half_open():
    assert (ms(WINDOWS["AIAUSDT"][1])-ms(WINDOWS["AIAUSDT"][0]))//HOUR==48
    assert (ms(WINDOWS["EVAAUSDT"][1])-ms(WINDOWS["EVAAUSDT"][0]))//HOUR==144
    assert (ms(WINDOWS["FIGHTUSDT"][1])-ms(WINDOWS["FIGHTUSDT"][0]))//HOUR==144


def test_daily_mark_at_bangkok_midnight_and_terminal():
    start=ms(WINDOWS["AIAUSDT"][0]);end=ms(WINDOWS["AIAUSDT"][1])
    marks=[{"day_end_ms":start+j*HOUR,"equity":float(j)} for j in range(1,48)]
    marks.append({"day_end_ms":end-1,"equity":48.0})
    hourly,daily=hourly_metrics(marks,start,end,100)
    assert len(hourly)==48
    assert [x["end_ms"] for x in daily]==[start+24*HOUR,end]
    assert [x["net_pnl"] for x in daily]==[24.0,24.0]
