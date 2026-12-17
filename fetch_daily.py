# -*- coding: utf-8 -*-
"""纯债市场日报 - 每日抓数脚本（参数化日期）
用法: python fetch_daily.py [YYYY-MM-DD]   (默认今天)
输出: data/YYYY-MM-DD.json

数据源铁律:
- 国债(含30Y/50Y): tushare yc_cb (中债国债收益率曲线, 第一顺位, 期限0~50Y)
- 国开/中票AAA/中票AA+/存单AAA: 中国货币网 bond_china_close_return (tushare未覆盖, 降级)
  * 国开只保留 1/3/5/10Y —— 超长端(30Y)国开无活跃券(存量老券21国开21成交仅2亿), 不纳入
- DR001/R001: 中国货币网回购定盘利率 (FDR001≈DR001, FR001≈R001 定盘口径)
"""
import os, sys, json, time, urllib.request, datetime as dt
for k in ('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy','ALL_PROXY','all_proxy'):
    os.environ.pop(k, None)

import akshare as ak
import pandas as pd

TS_URL = "https://gateway.ryfunds.cn/mcp-servers/tushare-mcp"
TS_AUTH = "Bearer Va5P5wfN4dQWdpWE"

def ts_call(tool, params):
    body = json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":tool,"arguments":params}})
    last = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(TS_URL, data=body.encode('utf-8'),
                headers={"Authorization":TS_AUTH,"Content-Type":"application/json","Accept":"application/json, text/event-stream"})
            return json.loads(urllib.request.urlopen(req, timeout=40).read().decode('utf-8'))
        except Exception as e:
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise last

def ts_yc(d):
    """中债国债收益率曲线(到期) 某日 -> {期限:收益率}"""
    r = ts_call("yc_cb", {"trade_date": d.replace("-",""), "ts_code":"1001.CB", "curve_type":"0"})
    rows = json.loads(r["result"]["content"][0]["text"])
    return {round(float(x["curve_term"]),4): float(x["yield"]) for x in rows}

def is_trade_date(d):
    """判断是否交易日"""
    end = dt.date.fromisoformat(d).strftime("%Y%m%d")
    r = ts_call("trade_cal", {"exchange":"SSE", "start_date":end, "end_date":end, "is_open":"1"})
    rows = json.loads(r["result"]["content"][0]["text"])
    return any(x["cal_date"] == end for x in rows)

def prev_trade_date(d):
    """前一交易日"""
    start = (dt.date.fromisoformat(d) - dt.timedelta(days=15)).strftime("%Y%m%d")
    end = dt.date.fromisoformat(d).strftime("%Y%m%d")
    r = ts_call("trade_cal", {"exchange":"SSE", "start_date":start, "end_date":end, "is_open":"1"})
    rows = json.loads(r["result"]["content"][0]["text"])
    dates = sorted(set(x["cal_date"] for x in rows))
    target = d.replace("-","")
    prev = [x for x in dates if x < target]
    if not prev:
        raise RuntimeError("无前一交易日")
    p = prev[-1]
    return f"{p[:4]}-{p[4:6]}-{p[6:]}"

def resolve_trade_date(d):
    """非交易日自动回退到最近一个交易日"""
    cur = dt.date.fromisoformat(d)
    for _ in range(15):
        if is_trade_date(cur.strftime("%Y-%m-%d")):
            return cur.strftime("%Y-%m-%d")
        cur -= dt.timedelta(days=1)
    return d

def cm_curve(symbol, d):
    df = ak.bond_china_close_return(symbol=symbol, period="1",
        start_date=d.replace("-",""), end_date=d.replace("-",""))
    return {round(float(r["期限"]),4): float(r["到期收益率"]) for _, r in df.iterrows()}

def pick(curve, terms):
    return {str(int(t))+"Y": curve.get(round(float(t),4)) for t in terms}

def main():
    raw = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().strftime("%Y-%m-%d")
    today = resolve_trade_date(raw)
    if today != raw:
        print(f"[fetch] {raw} 非交易日，回退到 {today}")
    prev = prev_trade_date(today)
    print(f"[fetch] {today}  前一交易日 {prev}")

    result = {"meta": {"date": today, "prev": prev,
        "source": "国债=tushare中债国债收益率曲线; 国开/中票/存单=中国货币网收益率曲线; DR/R=中国货币网回购定盘利率"}}

    # 1. 国债 (含 30Y/50Y)
    gz_t, gz_p = ts_yc(today), ts_yc(prev)
    result["国债"] = {}
    for t in [1,3,5,10,30,50]:
        k = round(float(t),4)
        tv, pv = gz_t.get(k), gz_p.get(k)
        result["国债"][f"{t}Y"] = {"today": tv, "prev": pv,
            "chg_bp": round((tv-pv)*100,2) if (tv is not None and pv is not None) else None}

    # 2. 国开/中票/存单 (中国货币网; 国开/中票 只到 10Y)
    cm = {
        "国开": ("政策性金融债(国开)", [1,3,5,10]),
        "中票AAA": ("中短期票据(AAA)", [1,3,5,10]),
        "中票AA+": ("中短期票据(AA+)", [1,3,5,10]),
    }
    for name,(sym,terms) in cm.items():
        cur_t = cm_curve(sym, today); time.sleep(0.5)
        cur_p = cm_curve(sym, prev); time.sleep(0.5)
        result[name] = {}
        for t in terms:
            k = round(float(t),4)
            tv, pv = cur_t.get(k), cur_p.get(k)
            result[name][f"{t}Y"] = {"today": tv, "prev": pv,
                "chg_bp": round((tv-pv)*100,2) if (tv is not None and pv is not None) else None}

    # 存单 1Y
    cd_t = cm_curve("同业存单(AAA)", today); time.sleep(0.5)
    cd_p = cm_curve("同业存单(AAA)", prev)
    tv, pv = cd_t.get(1.0), cd_p.get(1.0)
    result["cd1y"] = {"today": tv, "prev": pv,
        "chg_bp": round((tv-pv)*100,2) if (tv is not None and pv is not None) else None}

    # 3. 回购定盘利率 DR001/R001
    fr = ak.repo_rate_query("回购定盘利率")
    fdr = ak.repo_rate_query("银银间回购定盘利率")
    def gv(df, col, d):
        row = df[df["date"] == pd.to_datetime(d).date()]
        if row.empty: return None
        v = row.iloc[0][col]; return float(v) if pd.notna(v) else None
    result["repo"] = {}
    for col, key in [("FR001","R001"),("FDR001","DR001"),("FR007","R007"),("FDR007","DR007")]:
        df = fr if col.startswith("FR") else fdr
        tv, pv = gv(df,col,today), gv(df,col,prev)
        result["repo"][key] = {"today": tv, "prev": pv,
            "chg_bp": round((tv-pv)*100,2) if (tv is not None and pv is not None) else None}

    # 4. 趋势 (近15交易日 资金 / 近12 交易日 1Y CD / 近10 交易日 30Y国债)
    fr_s, fdr_s = fr.sort_values("date"), fdr.sort_values("date")
    trend = {"dates":[], "DR001":[], "R001":[]}
    for _, row in fr_s.tail(15).iterrows():
        trend["dates"].append(str(row["date"])); trend["R001"].append(float(row["FR001"]))
    for _, row in fdr_s.tail(15).iterrows():
        trend["DR001"].append(float(row["FDR001"]))
    cd_dates = [str(x) for x in fr_s.tail(12)["date"]]
    cd_trend = []
    for d in cd_dates:
        try:
            v = cm_curve("同业存单(AAA)", d).get(1.0)
            cd_trend.append(round(v,4) if v is not None else None); time.sleep(0.4)
        except Exception:
            cd_trend.append(None)
    trend["CD1Y_dates"] = cd_dates; trend["CD1Y"] = cd_trend
    result["trend"] = trend

    # 30Y国债近30交易日走势（数据尽量全）
    y30_dates, y30 = [], []
    cal = ts_call("trade_cal", {"exchange":"SSE","start_date":(dt.date.fromisoformat(today)-dt.timedelta(days=65)).strftime("%Y%m%d"),"end_date":today.replace("-",""),"is_open":"1"})
    cal_dates = sorted(set(x["cal_date"] for x in json.loads(cal["result"]["content"][0]["text"])))
    for cd_ in cal_dates[-30:]:
        dd = f"{cd_[:4]}-{cd_[4:6]}-{cd_[6:]}"
        try:
            v = ts_yc(dd).get(30.0)
            if v is not None:
                y30_dates.append(dd); y30.append(round(v,4))
        except Exception:
            pass
    result["trend30Y"] = {"dates": y30_dates, "yield": y30}

    # 5. 股市表现（上证/深成/创业板/科创50/北证50）
    stock = {}
    try:
        sr = ts_call("index_daily", {"trade_date": today.replace("-","")})
        srows = json.loads(sr["result"]["content"][0]["text"])
        smap = {"000001.SH":"上证指数","399001.SZ":"深证成指","399006.SZ":"创业板指","000688.SH":"科创50","000300.SH":"沪深300","899050.BJ":"北证50"}
        for x in srows:
            c = x.get("ts_code")
            if c in smap:
                stock[smap[c]] = {"close": round(float(x["close"]),2),
                                  "pct": round(float(x["pct_chg"]),2)}
    except Exception as e:
        stock = {"_err": str(e)}
    result["stock"] = stock

    # summary 占位
    result["summary"] = {"user": "", "ai": ""}

    os.makedirs("data", exist_ok=True)
    out = f"data/{today}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"[ok] 已写入 {out}")
    print("  国债30Y:", result["国债"]["30Y"])
    print("  国债10Y:", result["国债"]["10Y"])
    print("  国开10Y:", result["国开"]["10Y"])
    print("  DR001:", result["repo"]["DR001"], " R001:", result["repo"]["R001"], " CD1Y:", result["cd1y"])
    print("  股市:", json.dumps(result["stock"], ensure_ascii=False))
    print("  30Y走势点数:", len(y30_dates))

if __name__ == "__main__":
    main()
