import argparse
import json
import os
import random
import re
from pathlib import Path

import requests

OPENALEX_URL = "https://api.openalex.org/works"
TOPIC_GROUPS = {
    "self-driving": {
        "topic_ids": (
            "T11099", "T10191", "T10711", "T11325",
            "T10891", "T12153", "T10586", "T10805",
        ),
        "minimum_citations": 500,
    },
    "healthy-living": {
        "topic_ids": ("T10352", "T13861", "T10866", "T10010", "T10985", "T10342"),
        "minimum_citations": 2000,
    },
    "brain": {
        "topic_ids": ("T10581", "T10077", "T13219", "T10608", "T10429"),
        "minimum_citations": 2000,
    },
}
RESULTS_PER_PAGE = 100
MAX_PAGES = 5


def openalex_headers():
    return {"User-Agent": "arxiv-grabber/1.0"}


def find_pdf_url(work):
    if not work.get("open_access", {}).get("is_oa"):
        return None

    locations = [work.get("best_oa_location")]
    locations.extend(work.get("locations", []))
    for location in locations:
        if location and location.get("pdf_url"):
            return location["pdf_url"]
    return None


def fetch_candidate(topic_group, downloaded_ids):
    config = TOPIC_GROUPS[topic_group]
    cursor = "*"
    for _ in range(MAX_PAGES):
        params = {
            "filter": f"topics.id:{'|'.join(config['topic_ids'])}",
            "sort": "cited_by_count:desc",
            "per-page": RESULTS_PER_PAGE,
            "cursor": cursor,
            "select": "id,display_name,publication_year,cited_by_count,open_access,best_oa_location,locations",
        }
        email = os.environ.get("OPENALEX_EMAIL")
        if email:
            params["mailto"] = email
        response = requests.get(
            OPENALEX_URL, params=params, headers=openalex_headers(), timeout=30
        )
        response.raise_for_status()
        data = response.json()

        for work in data.get("results", []):
            work_id = work.get("id")
            if (
                not work_id
                or work_id in downloaded_ids
                or work.get("cited_by_count", 0) < config["minimum_citations"]
                or not find_pdf_url(work)
            ):
                continue
            return work

        cursor = data.get("meta", {}).get("next_cursor")
        if not cursor:
            break
    return None


def download_pdf(work, out_dir):
    paper_id = work["id"].rsplit("/", 1)[-1]
    title = re.sub(r"[^A-Za-z0-9._-]+", "_", work["display_name"]).strip("._")
    output_path = Path(out_dir) / f"{paper_id}_{title[:100] or 'paper'}.pdf"
    temporary_path = output_path.with_suffix(".pdf.part")

    with requests.get(find_pdf_url(work), stream=True, timeout=60) as response:
        response.raise_for_status()
        with temporary_path.open("wb") as file:
            first_chunk = True
            for chunk in response.iter_content(chunk_size=8192):
                if not chunk:
                    continue
                if first_chunk and not chunk.startswith(b"%PDF-"):
                    raise ValueError("OpenAlex PDF URL did not return a PDF file")
                first_chunk = False
                file.write(chunk)
            if first_chunk:
                raise ValueError("OpenAlex PDF URL returned an empty response")

    temporary_path.replace(output_path)
    return output_path


def read_history(history_path):
    if not history_path.exists():
        return []
    with history_path.open(encoding="utf-8") as file:
        return json.load(file)


def write_history(history_path, history):
    temporary_path = history_path.with_suffix(".json.tmp")
    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(history, file, indent=2)
    temporary_path.replace(history_path)


def select_topic_group(candidates, history):
    counts = {
        topic_group: sum(
            record.get("topic_group", {"robotics": "self-driving", "medical": "healthy-living"}.get(record.get("field"))) == topic_group
            for record in history
        )
        for topic_group in candidates
    }
    least_served = min(counts.values())
    least_served_groups = [
        topic_group
        for topic_group, count in counts.items()
        if count == least_served
    ]
    return random.choice(least_served_groups)


def main():
    parser = argparse.ArgumentParser(
        description="Download one highly cited, open-access paper from OpenAlex."
    )
    parser.add_argument(
        "--topic-group", choices=["all", *TOPIC_GROUPS], default="all",
        help="Topic group to search (default: balance all three groups).",
    )
    args = parser.parse_args()

    out_dir = Path(os.environ.get("PAPER_PATH", "papers"))
    out_dir.mkdir(parents=True, exist_ok=True)
    history_path = out_dir / "downloaded_papers.json"
    history = read_history(history_path)
    downloaded_ids = {record["id"] for record in history}
    topic_groups = list(TOPIC_GROUPS) if args.topic_group == "all" else [args.topic_group]
    candidates = {
        topic_group: work
        for topic_group in topic_groups
        if (work := fetch_candidate(topic_group, downloaded_ids)) is not None
    }

    if not candidates:
        raise RuntimeError("No unseen open-access papers met the citation cutoffs.")

    topic_group = select_topic_group(candidates, history)
    work = candidates[topic_group]
    output_path = download_pdf(work, out_dir)
    history.append({
        "id": work["id"],
        "topic_group": topic_group,
        "title": work["display_name"],
        "citations": work["cited_by_count"],
        "path": str(output_path),
    })
    write_history(history_path, history)

    print(f"Topic group: {topic_group}")
    print(f"Title: {work['display_name']}")
    print(f"Year: {work.get('publication_year', 'unknown')}")
    print(f"Citations: {work['cited_by_count']}")
    print(f"OpenAlex: {work['id']}")
    print(f"Saved to: {output_path}")


if __name__ == "__main__":
    main()
