# -*- coding: utf-8 -*-
"""给某日数据写入用户总结 / AI速览
用法: python add_summary.py YYYY-MM-DD --user "..." [--ai "..."]
"""
import os, sys, json, argparse

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("date")
    ap.add_argument("--user", default=None)
    ap.add_argument("--ai", default=None)
    args = ap.parse_args()

    path = f"data/{args.date}.json"
    if not os.path.exists(path):
        print(f"[err] {path} 不存在"); sys.exit(1)
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    d.setdefault("summary", {"user":"","ai":""})
    if args.user is not None:
        d["summary"]["user"] = args.user
    if args.ai is not None:
        d["summary"]["ai"] = args.ai
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    print(f"[ok] 已更新 {path} 的 summary")

if __name__ == "__main__":
    main()
