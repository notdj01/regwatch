from datetime import datetime, timezone

from app.graph.state import RegWatchState


REGULATORS_BY_REGION = {
    "US": ["SEC", "FINRA", "FTC", "IRS"],
    "EU": ["ESMA", "EBA", "EDPB"],
    "UK": ["FCA", "PRA", "ICO"],
    "IN": ["SEBI", "MCA", "RBI"],
    "GLOBAL": ["FATF", "IOSCO", "BIS"],
}


def run(state: RegWatchState) -> RegWatchState:
    profile = state["company_profile"]
    regions = [region.upper() for region in profile.get("regions", [])]
    regulators = sorted(
        {
            regulator
            for region in regions
            for regulator in REGULATORS_BY_REGION.get(region, REGULATORS_BY_REGION["GLOBAL"])
        }
    )

    state["company_context"] = {
        "company_name": profile["company_name"],
        "industry": profile["industry"],
        "regions": regions,
        "size": profile.get("size"),
        "applicable_regulators": regulators,
        "risk_appetite": profile.get("risk_appetite") or "medium",
        "last_updated": datetime.now(timezone.utc).isoformat(),
    }
    return state
