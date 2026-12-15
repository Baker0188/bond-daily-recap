# -*- coding: utf-8 -*-
"""纯债市场日报 - 飞书推送脚本
用法: python push_feishu.py <日期YYYY-MM-DD>
读取 data/<日期>.json，生成摘要推送飞书（bot 身份，发给用户 open_id）。
"""
import os, sys, json, subprocess

LARK_CLI = r"C:/Users/50403/.workbuddy/binaries/node/cli-connector-packages/node_modules/@larksuite/cli/bin/lark-cli.exe"
OPEN_ID = "ou_754cc92007386cd3e752c5c4a74b5153"
URL = "https://baker0188.github.io/bond-daily-recap/"

def lark_send(text):
    for k in ('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy','ALL_PROXY','all_proxy'):
        os.environ.pop(k, None)
    r = subprocess.run(
        [LARK_CLI, "im", "+messages-send", "--user-id", OPEN_ID, "--text", text],
        capture_output=True, text=True, encoding="utf-8", timeout=60)
    return r.stdout

def main():
    date = sys.argv[1] if len(sys.argv) > 1 else None
    path = f"data/{date}.json"
    if not os.path.exists(path):
        print(f"[err] {path} 不存在"); sys.exit(1)
    d = json.load(open(path, encoding="utf-8"))
    m = d["meta"]
    g = d["国债"]; cd = d["cd1y"]; repo = d["repo"]

    def f(v): return "—" if v is None else f"{v:.4f}"
    def chg(v):
        if v is None: return "—"
        return ("+" if v > 0 else "") + f"{v:.2f}bp"

    # 股市一句话
    stock_line = ""
    st = d.get("stock", {})
    if st and st.get("上证指数"):
        parts = []
        for n in ["上证指数", "深证成指", "创业板指", "科创50", "北证50"]:
            s = st.get(n)
            if s:
                p = s["pct"]
                parts.append(f"{n}{'+' if p>0 else ''}{p}%")
        stock_line = "，".join(parts)

    # 30Y 活跃券（26特国06）——收益率优先，净价兜底
    b30 = d.get("bond30Y", {})
    b30_line = ""
    if b30.get("today"):
        bt = b30["today"]
        if b30.get("unit") == "price":
            b30_line = f"30Y活跃券 {b30.get('name','')} 净价 {bt['close']} 元"
        else:
            bc = b30.get("chg")
            bc_txt = "—" if bc is None else (("+" if bc > 0 else "") + f"{bc}bp")
            b30_line = f"30Y活跃券 {b30.get('name','')} 收 {bt['close']}% ({bc_txt})"

    lines = [
        f"📊 纯债市场日报 · {m['date']}",
        "",
        "【收益率】",
        f"10Y国债 {f(g['10Y']['today'])}% ({chg(g['10Y']['chg_bp'])})",
        f"30Y国债 {f(g['30Y']['today'])}% ({chg(g['30Y']['chg_bp'])})",
        f"50Y国债 {f(g['50Y']['today'])}% ({chg(g['50Y']['chg_bp'])})",
        f"10Y国开 {f(d['国开']['10Y']['today'])}% ({chg(d['国开']['10Y']['chg_bp'])})",
    ]
    if b30_line:
        lines.append(b30_line)
    lines += [
        "",
        "【资金面】",
        f"DR001 {repo['DR001']['today']}%　R001 {repo['R001']['today']}%",
        f"1Y存单(AAA) {cd['today']}% ({chg(cd['chg_bp'])})",
    ]
    if stock_line:
        lines += ["", f"【股市】{stock_line}"]
    lines += ["", f"🔗 完整图表：{URL}?date={m['date']}"]
    text = "\n".join(lines)
    out = lark_send(text)
    print(out)
    print(f"[ok] 已推送 {m['date']} 日报")

if __name__ == "__main__":
    main()
