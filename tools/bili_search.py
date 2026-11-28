"""B站关键词搜索（只读）。

用途：给项目找参考素材时，先按关键词搜视频，按播放量排序，再决定要不要下载。
不登录、不写入任何东西；结果打印到终端。

用法：
  .venv/Scripts/python.exe tools/bili_search.py "鸟撞 玻璃" --limit 10
  .venv/Scripts/python.exe tools/bili_search.py "bird window collision" --order pubdate
"""

import argparse
import json
import re
import sys

import requests

SEARCH_API = "https://api.bilibili.com/x/web-interface/search/type"
HOME = "https://www.bilibili.com/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


def strip_tags(text):
    return re.sub(r"<[^>]+>", "", text or "")


def search(keyword, limit=10, page=1, order="totalrank"):
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Referer": HOME, "Accept-Language": "zh-CN,zh;q=0.9"})
    # 先访问首页拿 buvid3 之类的匿名 cookie，否则搜索接口可能返回 -412
    try:
        session.get(HOME, timeout=15)
    except requests.RequestException as e:
        print(f"访问首页失败：{e}", file=sys.stderr)
    params = {
        "search_type": "video",
        "keyword": keyword,
        "page": page,
        "order": order,
    }
    resp = session.get(SEARCH_API, params=params, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != 0:
        raise SystemExit(f"接口返回错误：code={data.get('code')} message={data.get('message')}")
    items = (data.get("data") or {}).get("result") or []
    rows = []
    for it in items:
        rows.append({
            "bvid": it.get("bvid"),
            "title": strip_tags(it.get("title")),
            "author": it.get("author"),
            "play": it.get("play"),
            "danmaku": it.get("video_review"),
            "duration": it.get("duration"),
            "pubdate": it.get("pubdate"),
            "url": f"https://www.bilibili.com/video/{it.get('bvid')}",
        })
    rows.sort(key=lambda r: r.get("play") or 0, reverse=True)
    return rows[:limit]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("keyword")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--order", default="totalrank",
                   choices=["totalrank", "click", "pubdate", "dm", "stow"])
    p.add_argument("--json", action="store_true", help="输出 JSON")
    args = p.parse_args()

    rows = search(args.keyword, args.limit, args.page, args.order)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    if not rows:
        print("没有结果。")
        return
    for i, r in enumerate(rows, 1):
        print(f"{i}. {r['title']}")
        print(f"   {r['bvid']} ｜ {r['author']} ｜ 播放 {r['play']} ｜ {r['duration']} ｜ {r['url']}")


if __name__ == "__main__":
    main()
