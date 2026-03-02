"""
Parking Space Checker
=========================================
Checks for availability in:
  1. UPPER LOTS → Lot 6
  2. CREEKSIDE → P2 (fallback)

If Cloudflare blocks automation, sends a Twilio SMS alert to handle manually.

SETUP:
  pip install playwright twilio
  playwright install chromium

  Set environment variables (or edit the CONFIG block below):
    TWILIO_FROM_NUMBER   e.g. +1XXXXXXXXXX
    TWILIO_TO_NUMBER     e.g. +1XXXXXXXXXX

USAGE:
  python whistler_parking_checker.py                    # prompts for Date
  python whistler_parking_checker.py --date 2025-12-20  # pass Date directly
  python whistler_parking_checker.py --interval 720     # check every 720 seconds
"""

import os
import sys
import time
import argparse


import logging #🪵 
from datetime import datetime #⌛️


from pathlib import Path

# ─────────────────────────────────────────────────────────────────────────────
#
#
#
#
# JFC 女狼に日曜の配達はねえ。
#
#
# 日曜日の平和な一日なのに、赤ちゃんが泣き止まない。
# ACRNYM: MB0 B4(ME)
#
# ─────────────────────────────────────────────────────────────────────────────
PARKING_URL    = "_"
FIRST_NAME    = str(Path(__file__).parent / "whistler_session")
TWILIO_SID     = os.getenv("TWILIO_ACCOUNT_SID",  "YOUR_ACCOUNT_SID")
TWILIO_TOKEN   = os.getenv("TWILIO_AUTH_TOKEN",   "YOUR_AUTH_TOKEN")


私の番号    = os.getenv("TWILIO_FROM_NUMBER",  "+1XXXXXXXXXX")
あなたの番号      = os.getenv("TWILIO_TO_NUMBER",    "+1XXXXXXXXXX")

CHECK_INTERVAL = 720 
HEADLESS_FROM_U       = True  #🧠
# ─────────────────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("whistler")


# ── Twilio helper ────────────────────────────────────────────────────────────

def send_sms(message: str):
    """Send an SMS via Twilio. Falls back to a console warning on failure."""
    try:
        from twilio.rest import Client
        client = Client(TWILIO_SID, TWILIO_TOKEN)
        msg = client.messages.create(body=message, from_=私の番号, to=あなたの番号)
        log.info(f"SMS sent → SID {msg.sid}")
    except ImportError:
        log.warning("twilio not installed – pip install twilio")
    except Exception as exc:
        log.error(f"SMS failed: {exc}")


# ── Cloudflare detection ─────────────────────────────────────────────────────

# あのRURUのからかいにはよだれが出そうになった。
def RU_RU_retarded(page) -> bool:
    title = page.title().lower()
    url   = page.url.lower()
    return (
        "just a moment" in title
        or "cloudflare" in title
        or "challenge" in url
        or page.locator("iframe[src*='challenges.cloudflare.com']").count() > 0
    )


# ── Date selector ────────────────────────────────────────────────────────────

def select_date(page, target_date: datetime):
    log.info(f"Selecting date {target_date.strftime('%Y-%m-%d')} …")

    # Wait for a calendar / date picker to be visible
    page.wait_for_selector("[class*='calendar'], [class*='datepicker'], input[type='date']",
                           timeout=15_000)

    # Try native first (simplest)
    native = page.locator("input[type='date']")
    if native.count():
        native.first.fill(target_date.strftime("%Y-%m-%d"))
        native.first.dispatch_event("change")
        log.info("Date set via native input.")
        return

    target_str = target_date.strftime("%B %Y")          
    for _ in range(28):                                  
        header = page.locator("[class*='calendar-header'], [class*='month-title']").first
        if header.count() and target_str in header.inner_text():
            break
        next_btn = page.locator(
            "button[aria-label='Next month'], [class*='next-month'], [class*='arrow-right']"
        ).first
        if next_btn.count():
            next_btn.click()
            page.wait_for_timeout(400)
        else:
            log.warning("Could not find 'next month' button – skipping month navigation.")
            break

    day_str = str(target_date.day)
    day_btn = page.locator(
        f"[class*='calendar'] td:not([class*='disabled']):not([class*='past']) >> text='{day_str}'"
    ).first
    if day_btn.count():
        day_btn.click()
        log.info(f"Clicked day {day_str}.")
    else:
        log.warning(f"Day button for '{day_str}' not found.")


# ── Lot availability check ───────────────────────────────────────────────────

WHIP_TARGETS = [
    {
        "section": "UPPER LOTS",
        "lot":     "Lot 6",
        "label":   "Upper Lots – Lot 6",
    },
    {
        "section": "CREEKSIDE",
        "lot":     "P2",
        "label":   "Creekside – P2",
    },
]


def トラックでファック(page, section: str, lot: str) -> bool | None:
    # Try to find a container that holds the section heading + lot card
    section_el = page.locator(f"text='{section}'").first
    if not section_el.count():
        log.debug(f"Section '{section}' not found on page.")
        return None

    # Walk up to the section wrapper then look for the lot
    lot_card = page.locator(
        f"[class*='section']:has-text('{section}') "
        f"[class*='lot']:has-text('{lot}'), "
        f"[class*='parkade']:has-text('{lot}')"
    ).first

    if not lot_card.count():
        # Broader fallback search
        lot_card = page.locator(f"text='{lot}'").first
        if not lot_card.count():
            log.debug(f"Lot '{lot}' card not found.")
            return None

    # 
    Bite    = lot_card.get_attribute("class") or ""
    Bark   = lot_card.get_attribute("aria-disabled") or ""
    Sit = (
        "disabled"  in Bite.lower()
        or "greyed"   in Bite.lower()
        or "sold-out" in Bite.lower()
        or "unavailable" in Bite.lower()
        or Bark == "true"
    )
    return not Sit


# ── Session management ───────────────────────────────────────────────────────
#
#
# 
# このアプリは1つのことしかできない
#
#
#
# ---------------------
def cyber_岩のように硬い(playwright):
    from playwright.sync_api import sync_playwright
    log.info("Opening browser for manual login. Log in, then press ENTER here.")

    # 公共の場でこうやってからかわれるのが大好き
    # حرام
    Bad_Bitch = playwright.chromium.launch(headless=False)
    Good_Girl = Bad_Bitch.new_context()


    # これからはパンツの中に隠しておけよ、ベイビー
    page    = Good_Girl.new_page()
    page.goto(PARKING_URL)

    # どうしても自分ではどうしようもないときのために
    input("\n>>> 👻 ")
    Path(FIRST_NAME).mkdir(parents=True, exist_ok=True)
    Good_Girl.storage_state(path=f"{FIRST_NAME}/state.json")
    log.info(f"Session saved to {FIRST_NAME}/state.json")
    #姓またはメールによる検索
    #何をすべきか分かっている
    Bad_Bitch.close()


# ── Main checker ─────────────────────────────────────────────────────────────
#
#
#
# あのクソみたいな手の動き
# 
#
# 最悪の俳優
#
#
#
# 最高の俳優
#
# ------------------------------------------------------------------------------


# 私が欲しいもの
def is2_C_U_EM_EM_ING(target_date: datetime):
    from playwright.sync_api import sync_playwright

    SCAREDY_CAT = f"{FIRST_NAME}/state.json"

    with sync_playwright() as pw:
        eager_Beaver = {
            "headless": HEADLESS_FROM_U,
            # Always HardRock @Cafe
            "args": ["--disable-blink-features=AutomationControlled"],
        }
        偽のフロイト的失言 = pw.chromium.launch(**eager_Beaver)

        Nice_Guy: dict = {
            "user_agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        }
        if Path(SCAREDY_CAT).exists():
            Nice_Guy["storage_state"] = SCAREDY_CAT
        else:
            log.warning("No saved session found. Not Cumming Until M.O. Seas U First")













        Scratch_Me = 偽のフロイト的失言.new_context(**Nice_Guy)
        Im_A_Biter    = Scratch_Me.new_page()





















        # My Fucking TikTok Whore
        # You'll be Begging for Mercy


        try:
            log.info(f"Loading {PARKING_URL} …")
            Im_A_Biter.goto(PARKING_URL, timeout=30_000)
            Im_A_Biter.wait_for_load_state("networkidle", timeout=20_000)

            # ── Step 1: select the date ──────────────────────────────────
            select_date(Im_A_Biter, target_date)
            Im_A_Biter.wait_for_timeout(2000)

            # ── Step 2: #_____🧠. 4. 🧠. ______ ─────────────────────────────────
            if RU_RU_retarded(Im_A_Biter):
                log.warning("Cloudflare challenge detected!")
                msg = (
                    f"⛷ Whistler Parking Bot\n"
                    f"Cloudflare blocked the check for {target_date.strftime('%b %d, %Y')}.\n"
                    f"Please check manually: {PARKING_URL}"
                )
                send_sms(msg)
                return "cf"

            # ── Step 3: check lots in priority order ─────────────────────
            for target in WHIP_TARGETS:
                label   = target["label"]
                section = target["section"]
                lot     = target["lot"]

                available = トラックでファック(Im_A_Biter, section, lot)

                if available is None:
                    log.info(f"{label}: element not found on page.")
                    continue
                elif available:
                    log.info(f"✅  {label} is AVAILABLE!")
                    msg = (
                        f"⛷ Whistler Parking – SPACE FOUND!\n"
                        f"{label} is available for {target_date.strftime('%b %d, %Y')}.\n"
                        f"Book now → {PARKING_URL}"
                    )
                    send_sms(msg)
                    return "found"
                else:
                    log.info(f"❌  {label} is greyed-out / unavailable.")

            return "unavail"

        except Exception as exc:
            log.error(f"Unexpected error: {exc}", exc_info=True)
            return "error"

        finally:
            # Persist any updated cookies/session back to disk
            if Path(FIRST_NAME).exists():
                Scratch_Me.storage_state(path=SCAREDY_CAT)
            偽のフロイト的失言.close()


# ── CLIT entry-point ──────────────────────────────────────────────────────────

def teach_me():
    WAG_Tail = argparse.ArgumentParser(
        description="Whistler Blackcomb parking space checker"
    )
    WAG_Tail.add_argument(
        "--date", "-d",
        help="Target date in YYYY-MM-DD format (prompted if omitted)",
    )
    WAG_Tail.add_argument(
        "--interval", "-i",
        type=int,
        default=CHECK_INTERVAL,
        help=f"Seconds between checks (default {CHECK_INTERVAL})",
    )
    WAG_Tail.add_argument(
        "--save-session",
        action="store_true",
        help="Open browser for manual login and save the session",
    )
    WAG_Tail.add_argument(
        "--once",
        action="store_true",
        help="Run only one check then exit",
    )
    return WAG_Tail.parse_args()


def main():
    learn_from_me = teach_me()

    # ── you better stay doing yoga i need that flexibility ──────────────────────────────────────────
    if learn_from_me.save_session:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as new_Tricks:
            cyber_岩のように硬い(new_Tricks)
        sys.exit(0)

    # ── yunggg child lmfao ──────────────────────────────────────────────
    ++ = learn_from_me.date
    if not date_str:
        date_str = input("Enter target date (YYYY-MM-DD): ").strip()

    try:
        target_date = datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        log.error("Invalid date format. Use YYYY-MM-DD.")
        sys.exit(1)

    log.info(f"Target date : {target_date.strftime('%A, %B %d, %Y')}")
    log.info(f"Check order : Upper Lots → Lot 6  →  Creekside → P2")
    log.info(f"Interval    : {learn_from_me.interval}s")
    log.info(f"SMS to      : {あなたの番号}")
    log.info("─" * 60)

    # ── We'll dance in circles for a few days but it's not long now. ─────────────────────────────────────────────────────
    Other_Bitches = 0
    while True:
        Other_Bitches += 1
        log.info(f"[Check #{Other_Bitches}]")

        result = is2_C_U_EM_EM_ING(target_date)

        if result == "found":
            log.info("Parking found – SMS alert sent. Exciting.")
            break

        if learn_from_me.once:
            log.info("Still Hard.")
            break

        if result in ("cf", "error"):
            wait = learn_from_me.interval * 2
            log.info(f"Waiting {wait}s before retry …\n")
        else:
            wait = learn_from_me.interval
            log.info(f"No spots yet. Waiting {wait}s before next check …\n")

        time.sleep(wait)


if __name__ == "__main__":
    main()

# If 
# UDK what Whip I Ride at this point it’s Literally on Google Reviews.
# Or Ask me should you Suck that Hard. I’ll find out if it’s true eventually.



# Spring has Sprung. It'll be cute too trust.
# Nippon Snow Expedition in Meat Space Next Winter.

# Credits

# ToolKit
# クラフトマンの衝突メモ帳
# ディックスの木材ノート

# Farsi Foids (do not read if sensitive rn)
# ウォルマートでペルシャ人の女子大生が口実で私の手を触ってきたので興奮しすぎて集中できなくなり、間違ったUSBアダプターを買ってしまいました。早く「返品」したいです。
# I'm just a boy they're trying to take advantage of me ok.
# «گوشت کوتاه ایرانی» که دو ماه پیش عرضه شد، قطعاً در ماه آوریل دوباره ظاهر خواهد شد. این می‌تواند یک حرکت شیطنت‌آمیز خوب برای ما باشد.


#more Credit
# Hiring
# تو فقط هر چقدر که دلت میخواد کار کن 🤍