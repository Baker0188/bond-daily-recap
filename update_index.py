# -*- coding: utf-8 -*-
"""更新 data/index.json 日期列表（按日期倒序）"""
import os, json, glob

def main():
    dates = []
    for f in glob.glob("data/20*.json"):
        b = os.path.basename(f)
        if b == "index.json":
            continue
        dates.append(b.replace(".json", ""))
    dates = sorted(dates, reverse=True)
    with open("data/index.json", "w", encoding="utf-8") as f:
        json.dump(dates, f, ensure_ascii=False, indent=2)
    print("[ok] data/index.json ->", dates)

if __name__ == "__main__":
    main()
