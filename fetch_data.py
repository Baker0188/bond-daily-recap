# -*- coding: utf-8 -*-
"""纯债市场日报 - 数据抓取脚本
数据源:
- 国债(含50Y): tushare yc_cb (中债国债收益率曲线)   [第一顺位]
- 国开/中票AAA/中票AA+/存单AAA: 中国货币网 bond_china_close_return  [tushare未覆盖,降级]
- DR001/R001: 中国货币网回购定盘利率 (FDR001~DR001, FR001~R001)
"""
import os, json, time, urllib.request
for k in ('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy','ALL_PROXY','all_proxy'):
    os.environ.pop(k, None)

import akshare as ak
import pandas as pd

TODAY = "2026-12-08"
PREV = "2026-12-07"

def ts_call(tool, params):
    body = json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":tool,"arguments":params}})
    req = urllib.request.Request("https://gateway.ryfunds.cn/mcp-servers/tushare-mcp",
        data=body.encode('utf-8'),
        headers={"Authorization":"Bearer Va5P5wfN4dQWdpWE","Content-Type":"application/json","Accept":"application/json, text/event-stream"})
    return json.loads(urllib.request.urlopen(req, timeout=40).read().decode('utf-8'))

def ts_yc(d):
    """获取中债国债收益率曲线(到期)某日的 {期限:收益率}"""
    r = ts_call("yc_cb", {"trade_date": d.replace("-",""), "ts_code":"1001.CB", "curve_type":"0"})
    rows = json.loads(r["result"]["content"][0]["text"])
    out = {}
    for x in rows:
        out[round(float(x["curve_term"]), 4)] = float(x["yield"])
    return out

def cm_curve(symbol, d):
    """中国货币网 某曲线某日的 {期限:到期收益率}"""
    df = ak.bond_china_close_return(symbol=symbol, period="1", start_date=d.replace("-",""), end_date=d.replace("-",""))
    out = {}
    for _, row in df.iterrows():
        out[round(float(row["期限"]), 4)] = float(row["到期收益率"])
    return out

def pick(curve, terms):
    """从曲线字典取指定期限"""
    res = {}
    for t in terms:
        key = round(float(t), 4)
        res[str(t)] = curve.get(key)
    return res

result = {}

# ============ 1. 国债 (tushare 中债, 含50Y) ============
print("抓取 国债曲线 ...")
gz_today = ts_yc(TODAY)
gz_prev = ts_yc(PREV)
gz_terms = [1,3,5,10,30,50]
result["国债"] = {}
for t in gz_terms:
    k = round(float(t),4)
    tv = gz_today.get(k); pv = gz_prev.get(k)
    chg = round((tv-pv)*100, 2) if (tv is not None and pv is not None) else None
    result["国债"][f"{t}Y"] = {"today": tv, "prev": pv, "chg_bp": chg}
print("  国债:", json.dumps(result["国债"], ensure_ascii=False))

# ============ 2. 国开 / 中票AAA / 中票AA+ / 存单 (中国货币网) ============
cm_symbols = {
    "国开": ("政策性金融债(国开)", [1,3,5,10,30]),
    "中票AAA": ("中短期票据(AAA)", [1,3,5,10]),
    "中票AA+": ("中短期票据(AA+)", [1,3,5,10]),
    "存单AAA_1Y": ("同业存单(AAA)", [1]),
}
for name,(sym,terms) in cm_symbols.items():
    print(f"抓取 {name} ({sym}) ...")
    try:
        cur_t = cm_curve(sym, TODAY)
        time.sleep(0.6)
        cur_p = cm_curve(sym, PREV)
        result[name] = {}
        for t in terms:
            k = round(float(t),4)
            tv = cur_t.get(k); pv = cur_p.get(k)
            chg = round((tv-pv)*100, 2) if (tv is not None and pv is not None) else None
            result[name][f"{t}Y"] = {"today": tv, "prev": pv, "chg_bp": chg}
        print("  ", name, json.dumps(result[name], ensure_ascii=False))
    except Exception as e:
        print("  ERR", name, repr(e))
    time.sleep(0.6)

# ============ 3. 回购定盘利率 (DR001/R001) ============
print("抓取 回购定盘利率 ...")
fr = ak.repo_rate_query("回购定盘利率")      # FR001 ~ R001
fdr = ak.repo_rate_query("银银间回购定盘利率") # FDR001 ~ DR001

def get_repo(df, col, d):
    row = df[df["date"] == pd.to_datetime(d).date()]
    if row.empty: return None
    v = row.iloc[0][col]
    return float(v) if pd.notna(v) else None

repo = {}
for col, key in [("FR001","R001"), ("FDR001","DR001")]:
    df = fr if col.startswith("FR") else fdr
    tv = get_repo(df, col, TODAY); pv = get_repo(df, col, PREV)
    chg = round((tv-pv)*100, 2) if (tv is not None and pv is not None) else None
    repo[key] = {"today": tv, "prev": pv, "chg_bp": chg}
# DR007/R007 附带给上下文
for col, key in [("FR007","R007"), ("FDR007","DR007")]:
    df = fr if col.startswith("FR") else fdr
    tv = get_repo(df, col, TODAY); pv = get_repo(df, col, PREV)
    chg = round((tv-pv)*100, 2) if (tv is not None and pv is not None) else None
    repo[key] = {"today": tv, "prev": pv, "chg_bp": chg}
result["repo"] = repo
print("  repo:", json.dumps(repo, ensure_ascii=False))

# ============ 4. 15日趋势 (DR001/R001/CD) ============
print("抓取 15日趋势 ...")
fr_sorted = fr.sort_values("date")
fdr_sorted = fdr.sort_values("date")
trend = {"dates": [], "DR001": [], "R001": []}
for _, row in fr_sorted.tail(15).iterrows():
    trend["dates"].append(str(row["date"]))
    trend["R001"].append(float(row["FR001"]))
for _, row in fdr_sorted.tail(15).iterrows():
    trend["DR001"].append(float(row["FDR001"]))

# 1Y CD 趋势(近12个交易日)
cd_trend_dates = [str(x) for x in fr_sorted.tail(12)["date"]]
cd_trend = []
for d in cd_trend_dates:
    try:
        c = cm_curve("同业存单(AAA)", d)
        v = c.get(1.0)
        cd_trend.append(round(v,4) if v is not None else None)
        time.sleep(0.4)
    except Exception as e:
        cd_trend.append(None)
trend["CD1Y_dates"] = cd_trend_dates
trend["CD1Y"] = cd_trend
result["trend"] = trend
print("  trend dates:", trend["dates"])
print("  R001:", trend["R001"])
print("  DR001:", trend["DR001"])
print("  CD1Y:", cd_trend_dates, cd_trend)

# ============ 5. 30Y国债近期趋势(验证"2.0→1.97") ============
print("抓取 30Y国债近期趋势 ...")
g30 = {}
for d in ["2026-11-25","2026-11-26","2026-11-27","2026-11-30","2026-12-01","2026-12-02","2026-12-03","2026-12-04","2026-12-05","2026-12-07","2026-12-08"]:
    try:
        y = ts_yc(d)
        g30[d] = y.get(30.0)
    except Exception as e:
        g30[d] = None
result["trend30Y"] = g30
print("  30Y:", json.dumps(g30, ensure_ascii=False))

# 保存
result["meta"] = {"today": TODAY, "prev": PREV, "source": "国债=tushare中债国债收益率曲线; 国开/中票/存单=中国货币网收益率曲线; DR/R=中国货币网回购定盘利率"}
with open("data.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
print("\n已保存 data.json")
