import os
import re
import sys
import json
import time
import random
import urllib.parse
import requests

USERNAME = sys.argv[1].strip().lstrip("@") if len(sys.argv) > 1 else "memember"
OUTPUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "library.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Origin": "https://soundcloud.com",
    "Referer": "https://soundcloud.com/",
}

MOOD_SEARCHES = {
    "sad": [
        "russian sad slowed reverb",
        "грустный постпанк slowed",
        "sad hyperpop slowed",
        "depressive russian phonk slowed",
    ],
    "happy": [
        "russian pop speed up",
        "nightcore russian dance",
        "hyperpop speed up russian",
        "jersey club russian remix",
    ],
    "rage": [
        "hardtekk russian",
        "aggressive drift phonk",
        "uptempo hardtekk",
        "russian rage bass boosted",
    ],
    "chill": [
        "russian cloud rap chill",
        "pluggnb russian chill",
        "night drive ambient wave",
        "lofi russian beats",
    ],
}


def get_client_id():
    print("[1/4] Получаю свежий client_id от SoundCloud...")
    r = requests.get("https://soundcloud.com/", headers=HEADERS, timeout=15)
    r.raise_for_status()
    scripts = re.findall(r'src="(https://a-v2\.sndcdn\.com/assets/[^"]+\.js)"', r.text)
    for s_url in reversed(scripts[-8:]):
        try:
            jr = requests.get(s_url, headers=HEADERS, timeout=12)
            m = re.search(r'client_id\s*:\s*"([a-zA-Z0-9]{32})"', jr.text) or re.search(
                r'client_id=([a-zA-Z0-9]{32})', jr.text
            )
            if m:
                print("      OK: client_id найден.")
                return m.group(1)
        except Exception:
            continue
    raise RuntimeError("Не удалось найти client_id SoundCloud. Проверь, включён ли VPN.")


def normalize(item, source_tag=""):
    if not isinstance(item, dict):
        return None
    t = item.get("track") if isinstance(item.get("track"), dict) else item
    if not t.get("id") or not t.get("title") or not t.get("permalink_url"):
        return None
    user = t.get("user") or {}
    art = t.get("artwork_url") or user.get("avatar_url") or ""
    if art:
        art = art.replace("-large.", "-t500x500.")
    desc = (t.get("description") or "")[:180].replace("\n", " ").strip()
    return {
        "id": int(t["id"]),
        "title": str(t["title"]),
        "artist": str(user.get("username") or "Unknown"),
        "genre": str(t.get("genre") or ""),
        "tags": str(t.get("tag_list") or ""),
        "desc": desc,
        "artwork": art,
        "duration": int(t.get("duration") or 0),
        "permalink_url": str(t["permalink_url"]),
        "source": source_tag,
    }


def fetch_all_likes(username, cid):
    print(f"[2/4] Качаю ВСЕ лайки аккаунта @{username}...")
    res = requests.get(
        f"https://api-v2.soundcloud.com/resolve?url=https://soundcloud.com/{urllib.parse.quote(username)}&client_id={cid}",
        headers=HEADERS,
        timeout=15,
    )
    res.raise_for_status()
    user_data = res.json()
    user_id = user_data["id"]

    likes = []
    seen = set()
    next_href = f"https://api-v2.soundcloud.com/users/{user_id}/likes?client_id={cid}&limit=200&offset=0&linked_partitioning=1"
    page = 0
    while next_href and page < 40:
        page += 1
        if "client_id=" not in next_href:
            next_href += ("&" if "?" in next_href else "?") + f"client_id={cid}"
        pr = requests.get(next_href, headers=HEADERS, timeout=15)
        if pr.status_code != 200:
            break
        payload = pr.json()
        for item in payload.get("collection", []):
            nt = normalize(item, "like")
            if nt and nt["id"] not in seen:
                seen.add(nt["id"])
                likes.append(nt)
        print(f"      Страница {page}: всего {len(likes)} лайков...")
        next_href = payload.get("next_href")

    return likes


def fetch_wave_pool(likes, cid):
    print("[3/4] Собираю рекомендации для «Моей Волны» и всех настроений...")
    rng = random.SystemRandom()
    wave = []
    seen = {t["id"] for t in likes}

    # 1. Related tracks from 18 random seeds across the ENTIRE likes library
    seeds = rng.sample(likes, min(18, len(likes))) if likes else []
    for idx, seed in enumerate(seeds, 1):
        try:
            rr = requests.get(
                f"https://api-v2.soundcloud.com/tracks/{seed['id']}/related?client_id={cid}&limit=15",
                headers=HEADERS,
                timeout=10,
            )
            if rr.status_code == 200:
                items = rr.json().get("collection", [])
                for raw in items[:10]:
                    nt = normalize(raw, f"Похоже на «{seed['title'][:26]}»")
                    if nt and nt["id"] not in seen:
                        seen.add(nt["id"])
                        wave.append(nt)
        except Exception:
            continue
        if idx % 6 == 0:
            print(f"      Подобрано похожих треков: {len(wave)}...")

    # 2. Mood-specific discovery tracks so sad/happy/rage/chill always have rich fresh options
    for mood_key, queries in MOOD_SEARCHES.items():
        for q in queries:
            try:
                sr = requests.get(
                    f"https://api-v2.soundcloud.com/search/tracks?q={urllib.parse.quote(q)}&client_id={cid}&limit=12",
                    headers=HEADERS,
                    timeout=10,
                )
                if sr.status_code == 200:
                    for raw in sr.json().get("collection", [])[:8]:
                        nt = normalize(raw, f"mood:{mood_key}")
                        if nt and nt["id"] not in seen:
                            seen.add(nt["id"])
                            wave.append(nt)
            except Exception:
                continue

    print(f"      Итого в пуле Волны: {len(wave)} новых треков.")
    return wave


def main():
    cid = get_client_id()
    likes = fetch_all_likes(USERNAME, cid)
    wave = fetch_wave_pool(likes, cid)

    data = {
        "username": USERNAME,
        "updated_at": int(time.time()),
        "total_likes": len(likes),
        "total_wave": len(wave),
        "likes": likes,
        "wave": wave,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)

    print(f"[4/4] ГОТОВО! Сохранено в {OUTPUT_FILE}")
    print(f"      Лайков: {len(likes)} | Треков в Волне: {len(wave)}")
    print("      Теперь просто закинь library.json, index.html и manifest.json в свой GitHub репозиторий!")


if __name__ == "__main__":
    main()
