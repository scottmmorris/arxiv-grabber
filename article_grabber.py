import requests
import datetime
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
import random
import re
from pathlib import Path
import os
import json

# Define constants
ARXIV_URL = "http://export.arxiv.org/api/query"
OPENALEX_URL = "https://api.openalex.org/authors"
TAXONOMY_URL = "https://arxiv.org/category_taxonomy"

# arXiv category pattern like cs.AI, astro-ph.GA, econ.EM
CATEGORY_PATTERN = re.compile(r'\b[a-z\-]+\.[A-Z]{2}\b')


def fetch_category_ids():
    """Fetch clean arXiv category IDs."""
    r = requests.get(TAXONOMY_URL, timeout=30)
    r.raise_for_status()

    soup = BeautifulSoup(r.text, "html.parser")

    categories = set()

    for h4 in soup.find_all("h4"):
        text = h4.get_text(" ", strip=True)

        match = CATEGORY_PATTERN.search(text)
        if match:
            categories.add(match.group(0))

    return sorted(categories)


def filter_categories(categories, exclude_groups=None):
    if not exclude_groups:
        return categories

    return [
        c for c in categories
        if c.split(".")[0] not in exclude_groups
    ]


def random_category(exclude_groups=None):
    cats = fetch_category_ids()
    cats = filter_categories(cats, exclude_groups)

    if not cats:
        raise ValueError("No categories left after filtering.")

    return random.choice(cats)

# Function to get the date of 7 days ago
def get_last_week_date():
    today = datetime.date.today()
    last_week = today - datetime.timedelta(days=7)
    return last_week.isoformat()

# Function to query arXiv for papers from the last week in a specific category
def get_arxiv_papers(category, last_week_date):
    params = {
        'search_query': f"cat:{category}",
        'start': 0,
        'max_results': 1,
        'sortBy': 'submittedDate',
        'sortOrder': 'descending'
    }
    response = requests.get(ARXIV_URL, params=params)
    if response.status_code == 200:
        return response.text
    else:
        raise Exception("Failed to fetch data from arXiv")

# Function to parse arXiv XML and extract papers published within the last week
def parse_arxiv_papers(xml_data, last_week_date):
    root = ET.fromstring(xml_data)
    papers = []

    for entry in root.findall("{http://www.w3.org/2005/Atom}entry"):
        published = entry.find("{http://www.w3.org/2005/Atom}published").text
        published_date = published.split("T")[0]

        # Check if the paper is from the last week
        if published_date >= last_week_date:
            title = entry.find("{http://www.w3.org/2005/Atom}title").text
            abstract = entry.find("{http://www.w3.org/2005/Atom}summary").text
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for entry in root.findall("atom:entry", ns):
                for link in entry.findall("atom:link", ns):
                    if link.attrib.get("type") == "application/pdf":
                        arxiv_id = link.attrib["href"]
            authors = [author.find("{http://www.w3.org/2005/Atom}name").text for author in entry.findall("{http://www.w3.org/2005/Atom}author")]
            
            papers.append({
                "title": title,
                "arxiv_id": arxiv_id,
                "authors": authors,
                "abstract": abstract
            })
    return papers

# Function to get the citation count for a given author using OpenAlex
def get_author_citations(author_name):
    params = {
        "search": author_name,
        "per-page": 1
    }
    response = requests.get(OPENALEX_URL, params=params)
    if response.status_code == 200:
        data = response.json()
        if data['meta']['count'] > 0:
            author_data = data['results'][0]
            return author_data['cited_by_count']
    return 0

# Function to sort papers by the lead author's total citations
def sort_papers_by_citations(papers):
    for paper in papers:
        lead_author = paper["authors"][0]  # Assuming the first author is the lead author
        citations = get_author_citations(lead_author)
        paper["citations"] = citations

    sorted_papers = sorted(papers, key=lambda x: x["citations"], reverse=True)
    return sorted_papers


def download_arxiv_pdf(arxiv_id: str, out_dir, category, citations, title):
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    text = re.sub(r'[<>:"/\\|?*\x00-\x1F ]', "_", title)
    text = text.rstrip(". ")
    output_path = Path(out_dir) / f"{category}_{citations}cite_{text}.pdf"

    with requests.get(arxiv_id, stream=True, timeout=60) as r:
        r.raise_for_status()

        with open(output_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)

    return output_path


def main():
    exclude = {"econ", "q-fin", "stat"}
    last_week_date = get_last_week_date()
    sorted_papers = [];

    while not sorted_papers:
        category = random_category(exclude)

        try:
            arxiv_data = get_arxiv_papers(category, last_week_date)
            papers = parse_arxiv_papers(arxiv_data, last_week_date)
            sorted_papers = sort_papers_by_citations(papers)

            # Print sorted papers with citation count
            for paper in sorted_papers:
                print(f"Title: {paper['title']}")
                print(f"Authors: {', '.join(paper['authors'])}")
                print(f"Citations: {paper['citations']}")
                print(f"arXiv ID: {paper['arxiv_id']}")
                print("-" * 80)

        except Exception as e:
            print(f"Error: {e}")

        if len(sorted_papers) > 0:
            path = download_arxiv_pdf(sorted_papers[0]['arxiv_id'], os.environ.get('PAPER_PATH', 'papers'), category, sorted_papers[0]['citations'], sorted_papers[0]['title'])
            print(f"Saved to: {path}")

            response = requests.post(
                url="https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {os.environ.get('API_KEY')}",
                    "Content-Type": "application/json",
                },
                data=json.dumps({
                    "model": "arcee-ai/trinity-mini:free",
                    "messages": [
                        {
                            "role": "user",
                            "content": f"Do not give any extra dialogue. Just rewrite this journal abstract in simple terms: {sorted_papers[0]['abstract']}"
                        }
                    ],
                    "reasoning": {"enabled": True}
                })
            )
            response = response.json()
            if "choices" in response:
                if len(response['choices']) > 0:
                    if "message" in response['choices'][0]:
                        response = response['choices'][0]['message']
                        print(response.get('content').encode('ascii', 'ignore'))

if __name__ == "__main__":
    main()
