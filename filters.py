from location_filter import filter_by_location


def matches(ap, criteria):
    """Check if a cochera listing matches the user's criteria.

    Cocheras have no rooms, so room-based criteria are ignored.
    """
    if ap["price"] is None:
        return False

    # Check price range
    if criteria.get("min_price") is not None and ap["price"] < criteria["min_price"]:
        return False
    if criteria.get("max_price") is not None and ap["price"] > criteria["max_price"]:
        return False

    # Check expensas only if available
    expensas = ap.get("expensas")
    if expensas is not None and criteria.get("max_expensas") is not None:
        if expensas > criteria["max_expensas"]:
            return False

    # Check total cost (price + expensas) if max_total_cost is specified
    if criteria.get("max_total_cost") is not None:
        total_cost = ap["price"] + (expensas or 0)
        if total_cost > criteria["max_total_cost"]:
            return False

    # Check location (zone 37-41 / 4-8). Listings whose location can't be
    # determined are excluded - cron_job resolves ambiguous addresses from the
    # URL slug / detail page before filtering, so unknowns here are truly blind.
    if not filter_by_location(ap, include_unknown=False):
        return False

    return True
