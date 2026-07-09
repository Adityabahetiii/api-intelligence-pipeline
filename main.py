import os
import csv
import time
import logging
import traceback
import threading
import concurrent.futures


from research_agent import research_app, EXTRACTION_FIELDS, HumanNeededError
from composio_helper import check_existing_toolkit

INPUT_CSV = os.environ.get("INPUT_CSV", "data/apps.csv")
OUTPUT_DIR = "output"
OUTPUT_CSV = os.environ.get("OUTPUT_CSV", os.path.join(OUTPUT_DIR, "research.csv"))
LOG_FILE = os.path.join(OUTPUT_DIR, "run.log")

# Pause between apps so we don't hammer Gemini's per-minute quota.
# Override with DELAY_BETWEEN_APPS in .env if you're on a paid tier and want it faster.
DELAY_BETWEEN_APPS = float(os.environ.get("DELAY_BETWEEN_APPS", 4))

EXTRA_FIELDS = ["composio_toolkit_exists", "composio_note"]
CSV_FIELDS = ["app_name"] + EXTRACTION_FIELDS + EXTRA_FIELDS + ["status", "needs_human", "error"]


def setup_logging():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_FILE),
            logging.StreamHandler(),
        ],
    )


def read_apps(path):
    apps = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = row.get("app_name") or row.get("name") or row.get("App") or list(row.values())[0]
            category = row.get("category_hint") or row.get("category") or "Unknown"
            website = row.get("website_hint") or row.get("website") or ""
            apps.append((name.strip(), category.strip(), website.strip()))
    return apps


def load_already_processed(path):
    processed = set()
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                processed.add(row["app_name"])
    return processed


csv_lock = threading.Lock()

def append_row(path, row):
    with csv_lock:
        write_header = not os.path.exists(path) or os.path.getsize(path) == 0
        with open(path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            if write_header:
                writer.writeheader()
            writer.writerow(row)


def main():
    setup_logging()
    logger = logging.getLogger("main")

    apps = read_apps(INPUT_CSV)
    logger.info(f"Loaded {len(apps)} apps from {INPUT_CSV}")

    already_processed = load_already_processed(OUTPUT_CSV)

    MAX_WORKERS = int(os.environ.get("MAX_WORKERS", 5))

    counters = {
        "success": 0,
        "failed": 0,
        "human_needed": 0,
        "skipped": 0,
        "total": len(apps)
    }
    counter_lock = threading.Lock()

    def process_app(i, app_name, category, website):
        if app_name in already_processed:
            with counter_lock:
                counters["skipped"] += 1
            return

        logger.info(f"[{i}/{counters['total']}] Processing: {app_name}")
        
        try:
            composio_info = check_existing_toolkit(app_name)
            result = research_app(app_name, category, website)
            row = {field: result.get(field, "") for field in EXTRACTION_FIELDS}
            row["app_name"] = app_name
            row["status"] = "success"
            row["needs_human"] = "No"
            row["error"] = ""
            
            with counter_lock:
                counters["success"] += 1
                
        except HumanNeededError as e:
            logger.warning(f"Human review needed for {app_name}: {e}")
            row = {field: "" for field in EXTRACTION_FIELDS}
            row["app_name"] = app_name
            row["status"] = "failed"
            row["needs_human"] = "Yes"
            row["error"] = str(e)
            
            with counter_lock:
                counters["human_needed"] += 1
                counters["failed"] += 1
                
        except Exception as e:
            logger.error(f"Failed processing {app_name}: {e}")
            logger.debug(traceback.format_exc())
            row = {field: "" for field in EXTRACTION_FIELDS}
            row["app_name"] = app_name
            row["status"] = "failed"
            row["needs_human"] = "Yes"
            row["error"] = str(e)
            
            with counter_lock:
                counters["human_needed"] += 1
                counters["failed"] += 1

        row["composio_toolkit_exists"] = composio_info.get("composio_toolkit_exists", "Unknown") if 'composio_info' in locals() else "Unknown"
        row["composio_note"] = composio_info.get("composio_note", "") if 'composio_info' in locals() else ""

        append_row(OUTPUT_CSV, row)
        
        with counter_lock:
            completed = counters["success"] + counters["failed"]
            skipped = counters["skipped"]
            remaining = counters["total"] - (completed + skipped)
            logger.info(
                f"[{i}/{counters['total']}] Completed: {app_name} | "
                f"Completed: {completed}, Failed: {counters['failed']}, "
                f"Skipped: {skipped}, Remaining: {remaining}"
            )
            
        time.sleep(DELAY_BETWEEN_APPS)

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = []
        for i, (app_name, category, website) in enumerate(apps, 1):
            futures.append(executor.submit(process_app, i, app_name, category, website))
        concurrent.futures.wait(futures)

    logger.info(
        f"Done. Success: {counters['success']}, Failed: {counters['failed']} "
        f"(of which flagged for human review: {counters['human_needed']}), "
        f"Skipped: {counters['skipped']}, Total: {counters['total']}"
    )


if __name__ == "__main__":
    main()
