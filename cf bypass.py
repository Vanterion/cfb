#!/usr/bin/env python3

from curl_cffi import requests as curl_requests
import time
import random
import sys
import logging

URL_TEST = "https://javwow.com/tag/%E0%B9%80%E0%B8%A2%E0%B9%87%E0%B8%94%E0%B9%81%E0%B8%A1%E0%B9%88/"
PROXY = None
USE_TOR = False
MAX_RETRIES = 8
TIMEOUT = 45
REQUEST_DELAY = (3, 8)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def get_proxy_config():
    if USE_TOR:
        return {"http": "socks5h://127.0.0.1:9050", "https": "socks5h://127.0.0.1:9050"}
    if PROXY:
        return {"http": PROXY, "https": PROXY}
    return None

BROWSER_PROFILES = [
    {"impersonate": "chrome"},
    {"impersonate": "firefox"},
    {"impersonate": "safari"},
    {"impersonate": "chrome_android"},
    {"impersonate": "safari_ios"},
]

def get_random_headers(profile):
    headers = {
        "Accept": random.choice([
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        ]),
        "Accept-Language": random.choice([
            "en-US,en;q=0.9",
            "en-US,en;q=0.9,th;q=0.8",
            "th-TH,th;q=0.9,en;q=0.8",
            "en-GB,en;q=0.9",
        ]),
        "Accept-Encoding": "gzip, deflate, br",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": random.choice(["none", "same-origin"]),
        "Sec-Fetch-User": "?1",
        "Cache-Control": random.choice(["max-age=0", "no-cache"]),
        "Connection": "keep-alive",
        "DNT": "1",
    }

    if "chrome" in profile.get("impersonate", ""):
        headers["sec-ch-ua"] = '"Chromium";v="134", "Not:A-Brand";v="24", "Google Chrome";v="134"'
        headers["sec-ch-ua-mobile"] = "?0"
        headers["sec-ch-ua-platform"] = random.choice(['"Windows"', '"macOS"', '"Linux"'])

    referers = [
        "https://www.google.com/",
        "https://www.google.co.th/",
        "https://search.yahoo.com/",
        "https://www.bing.com/",
        None,
    ]
    referer = random.choice(referers)
    if referer:
        headers["Referer"] = referer

    return headers

def bypass_cloudflare(url):
    logger.info(f"Start bypass: {url}")
    
    session = curl_requests.Session()
    proxies = get_proxy_config()
    if proxies:
        logger.info(f"Using proxy: {proxies}")
    
    last_profile = None
    cookies = {}

    for attempt in range(1, MAX_RETRIES + 1):
        available = [p for p in BROWSER_PROFILES if p != last_profile]
        profile = random.choice(available)
        last_profile = profile
        
        headers = get_random_headers(profile)
        impersonate = profile["impersonate"]
        
        logger.info(f"Attempt {attempt}/{MAX_RETRIES}")
        logger.info(f"Impersonate: {impersonate}")

        try:
            resp = session.get(
                url,
                headers=headers,
                impersonate=impersonate,
                timeout=TIMEOUT,
                proxies=proxies,
                allow_redirects=True,
            )

            if resp.cookies:
                cookies.update(dict(resp.cookies))
                logger.info(f"Cookies: {list(resp.cookies.keys())}")

            logger.info(f"Status: {resp.status_code}")

            if resp.status_code == 200:
                title = "No title"
                if "<title>" in resp.text:
                    title = resp.text.split("<title>")[1].split("</title>")[0].strip()
                
                cf_clearance = cookies.get("cf_clearance")
                
                logger.info(f"Page Size: {len(resp.text):,} chars")
                logger.info(f"Title: {title}")
                
                if cf_clearance:
                    logger.info(f"cf_clearance = {cf_clearance[:50]}...")
                else:
                    logger.info("Clean pass (no cf_clearance)")
                
                logger.info(resp.text[:300] + "...")
                return resp.text

            elif resp.status_code == 403:
                logger.warning("403 Forbidden -> switching fingerprint")
                cookies.clear()

            elif resp.status_code == 429:
                wait = random.uniform(15, 30)
                logger.warning(f"429 Rate Limit -> waiting {wait:.1f}s")
                time.sleep(wait)
                continue

            else:
                logger.warning(f"Status {resp.status_code} -> retrying")

        except Exception as e:
            logger.error(f"Error: {e}")

        delay = random.uniform(*REQUEST_DELAY)
        logger.info(f"Waiting {delay:.1f}s...")
        time.sleep(delay)

    logger.error("All attempts failed!")
    return None

if __name__ == "__main__":
    print("=" * 70)
    print("Cloudflare Bypass v2 - Dynamic Fingerprint")
    print("=" * 70)

    start = time.time()
    html = bypass_cloudflare(URL_TEST)
    elapsed = time.time() - start

    if html:
        print(f"Success! Time: {elapsed:.1f}s")
        print(f"HTML size: {len(html):,} chars")
    else:
        print(f"Failed after {elapsed:.1f}s")
        print("Suggestions:")
        print("  1. Set PROXY = 'http://user:pass@ip:port'")
        print("  2. Set USE_TOR = True (install tor first)")
        print("  3. Change URL_TEST")
        print("  4. Update: pip install -U curl_cffi")