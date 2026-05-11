from app.graph.state import RegWatchState


SOURCE_URLS = {
    "SEC": {"feed_type": "HTML", "url": "https://www.sec.gov/newsroom"},
    "FCA": {"feed_type": "HTML", "url": "https://www.fca.org.uk/news"},
    "ESMA": {"feed_type": "HTML", "url": "https://www.esma.europa.eu/press-news/esma-news"},
    "EBA": {"feed_type": "HTML", "url": "https://www.eba.europa.eu/publications-and-media/press-releases"},
    "SEBI": {"feed_type": "HTML", "url": "https://www.sebi.gov.in"},
    "EDPB": {"feed_type": "HTML", "url": "https://edpb.europa.eu/news/news_en"},
    "FATF": {"feed_type": "HTML", "url": "https://www.fatf-gafi.org/en/publications.html"},
    "FINRA": {"feed_type": "HTML", "url": "https://www.finra.org/media-center/news-releases"},
    "FTC": {"feed_type": "RSS", "url": "https://www.ftc.gov/news-events/news/press-releases/rss.xml"},
    "MCA": {
        "feed_type": "HTML",
        "url": "https://www.mca.gov.in/content/mca/global/en/mca/circular-notifications.html",
    },
}

JURISDICTIONS = {
    "SEC": "US",
    "FINRA": "US",
    "FTC": "US",
    "IRS": "US",
    "FCA": "UK",
    "PRA": "UK",
    "ICO": "UK",
    "ESMA": "EU",
    "EBA": "EU",
    "EDPB": "EU",
    "SEBI": "IN",
    "MCA": "IN",
    "RBI": "IN",
    "FATF": "GLOBAL",
    "IOSCO": "GLOBAL",
    "BIS": "GLOBAL",
}


def run(state: RegWatchState) -> RegWatchState:
    context = state["company_context"]
    regulators = context.get("applicable_regulators", [])
    state["fetch_tasks"] = [
        {
            "regulator": regulator,
            "feed_type": SOURCE_URLS.get(regulator, {}).get("feed_type", "HTML"),
            "url": SOURCE_URLS.get(regulator, {}).get("url", f"https://example.com/{regulator.lower()}"),
            "jurisdiction": JURISDICTIONS.get(regulator, "UNKNOWN"),
        }
        for regulator in regulators[:5]
    ]
    return state
