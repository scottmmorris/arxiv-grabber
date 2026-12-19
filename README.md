# arxiv-grabber

Downloads one highly cited, open-access paper from self-driving and sensing, healthy living, or brain science each time it runs. Discovery and citation counts come from OpenAlex. Papers are saved under `papers/` by default, and `papers/downloaded_papers.json` records downloaded OpenAlex work IDs so later runs skip them.

## Run

Install Python 3.8 or newer and the sole dependency:

```powershell
python -m pip install requests
python article_grabber.py
```

By default, the script balances downloads across the three topic groups. To limit a run to one group:

```powershell
python article_grabber.py --topic-group self-driving
python article_grabber.py --topic-group healthy-living
python article_grabber.py --topic-group brain
```

The script filters works using OpenAlex topic IDs, sorts them by citation count, and only considers records with an openly available PDF URL. The topic groups cover autonomous vehicle technology, localization, sensor fusion, inertial navigation, radar, optical sensing, physical activity, lifestyle, nutrition, sleep, and brain function. Minimum cutoffs are 500 citations for self-driving and sensing, and 2,000 for healthy living and brain science. Topic classification is not exhaustive, and citation counts vary by subfield and paper age; OpenAlex counts can change over time.

Set `PAPER_PATH` to change the output directory. Set `OPENALEX_EMAIL` to identify API requests to OpenAlex. Downloads are limited to PDFs marked open access by OpenAlex.

## Schedule on Windows

Weekly is a good starting cadence: each run downloads one paper, and the script balances the fields automatically. In Task Scheduler, create a weekly task and set:

- **Program/script:** the full path to your Python executable
- **Add arguments:** the full path to `article_grabber.py`
- **Start in:** the project folder

Use the same Python installation where `requests` is installed. A daily trigger also works if you prefer faster collection; each run still downloads at most one paper.
