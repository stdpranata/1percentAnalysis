"""
Fetch the IDX 'Pemegang Saham di atas 5%' PDF from the IDX announcement API.
Supports fetching the latest available report or a specific date.
"""

import os
from datetime import datetime, timedelta
import cloudscraper

BASE_URL = "https://www.idx.co.id/primary/ListedCompany/GetAnnouncement"
DOWNLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "downloads")


def fetch_idx_pdf(exact_date: str | None = None, log_callback=None) -> dict:
    """
    Fetch IDX announcements filtered by 'Pemegang Saham di atas 5%'
    and download the attachment containing '_lamp' in its filename.

    Parameters
    ----------
    exact_date : str | None
        None  → fetch the latest available report.
        str   → 'YYYYMMDD' to fetch the report for that specific date.
    log_callback : callable | None
        Optional function(str) to stream log messages to the UI.

    Returns
    -------
    dict with keys: title, announcementDate, attachmentUrl, fileName, savedPath

    Raises
    ------
    ValueError if no matching announcement or attachment is found.
    """

    def log(msg: str):
        if log_callback:
            log_callback(msg)
        print(msg)

    today_str = datetime.today().strftime("%Y%m%d")

    if exact_date is None:
        params = {
            "kodeEmiten": "",
            "emitenType": "*",
            "indexFrom": 0,
            "pageSize": 10,
            "dateFrom": "19010101",
            "dateTo": today_str,
            "lang": "id",
            "keyword": "Pemegang Saham di atas 5%",
        }
    else:
        dt_from = datetime.strptime(exact_date, "%Y%m%d")
        dt_to = dt_from + timedelta(days=7)
        params = {
            "kodeEmiten": "",
            "emitenType": "*",
            "indexFrom": 0,
            "pageSize": 10,
            "dateFrom": exact_date,
            "dateTo": dt_to.strftime("%Y%m%d"),
            "lang": "id",
            "keyword": "Pemegang Saham di atas 5%",
        }

    log("Connecting to IDX API...")
    scraper = cloudscraper.create_scraper()
    response = scraper.get(BASE_URL, params=params)
    response.raise_for_status()

    data = response.json().get("Replies", [])
    if not data:
        raise ValueError("No announcements found for the given parameters.")

    data.sort(
        key=lambda x: x["pengumuman"].get("TglPengumuman") or "",
        reverse=True,
    )

    os.makedirs(DOWNLOAD_DIR, exist_ok=True)

    for item in data:
        pengumuman = item["pengumuman"]
        attachments = item.get("attachments", [])
        tgl_pengumuman = pengumuman.get("TglPengumuman", "")

        for attachment in attachments:
            file_name = attachment.get("OriginalFilename", "")
            if "_lamp" not in file_name.lower():
                continue

            date_str = datetime.strptime(
                tgl_pengumuman[:10], "%Y-%m-%d"
            ).strftime("%Y%m%d")

            if exact_date and date_str != exact_date:
                continue

            # Skip if already downloaded
            existing = os.listdir(DOWNLOAD_DIR)
            already_exists = any(
                f.startswith(date_str) and "_lamp" in f.lower()
                for f in existing
            )
            if already_exists:
                save_path = os.path.join(DOWNLOAD_DIR, file_name)
                log(f"File already downloaded for {date_str}, skipping.")
                return {
                    "title": pengumuman.get("JudulPengumuman"),
                    "announcementDate": tgl_pengumuman,
                    "attachmentUrl": attachment.get("FullSavePath"),
                    "fileName": file_name,
                    "savedPath": save_path,
                    "reportDate": date_str,
                }

            save_path = os.path.join(DOWNLOAD_DIR, file_name)
            log(f"Downloading {file_name} ...")
            pdf_data = scraper.get(attachment["FullSavePath"])
            pdf_data.raise_for_status()
            with open(save_path, "wb") as f:
                f.write(pdf_data.content)
            log(f"Saved to {save_path}")

            return {
                "title": pengumuman.get("JudulPengumuman"),
                "announcementDate": tgl_pengumuman,
                "attachmentUrl": attachment.get("FullSavePath"),
                "fileName": file_name,
                "savedPath": save_path,
                "reportDate": date_str,
            }

    raise ValueError("No '_lamp' attachment found for the given parameters.")


def list_available_reports() -> list[dict]:
    """
    Query the IDX API and return all available 'Pemegang Saham di atas 5%'
    announcements (up to pageSize), without downloading.

    Returns list of dicts: {title, announcementDate, reportDate, attachmentUrl, fileName}
    """
    today_str = datetime.today().strftime("%Y%m%d")
    params = {
        "kodeEmiten": "",
        "emitenType": "*",
        "indexFrom": 0,
        "pageSize": 20,
        "dateFrom": "19010101",
        "dateTo": today_str,
        "lang": "id",
        "keyword": "Pemegang Saham di atas 5%",
    }

    scraper = cloudscraper.create_scraper()
    response = scraper.get(BASE_URL, params=params)
    response.raise_for_status()

    data = response.json().get("Replies", [])
    results = []

    for item in data:
        pengumuman = item["pengumuman"]
        tgl_pengumuman = pengumuman.get("TglPengumuman", "")
        date_str = datetime.strptime(
            tgl_pengumuman[:10], "%Y-%m-%d"
        ).strftime("%Y%m%d") if tgl_pengumuman else ""

        for attachment in item.get("attachments", []):
            file_name = attachment.get("OriginalFilename", "")
            if "_lamp" not in file_name.lower():
                continue
            results.append({
                "title": pengumuman.get("JudulPengumuman"),
                "announcementDate": tgl_pengumuman,
                "reportDate": date_str,
                "attachmentUrl": attachment.get("FullSavePath"),
                "fileName": file_name,
            })

    results.sort(key=lambda x: x["reportDate"], reverse=True)
    return results
