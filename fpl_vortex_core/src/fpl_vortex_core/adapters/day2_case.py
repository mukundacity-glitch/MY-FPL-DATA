"""Exact isolated Day 2 runner case score; editorial ranking, not xPts."""

def _vx_percentile(values, value, higher=True):
    nums = [x for x in values if x is not None]
    if value is None or not nums:
        return 0.5
    if len(nums) == 1:
        return 1.0
    if higher:
        below = sum(1 for x in nums if x < value)
    else:
        below = sum(1 for x in nums if x > value)
    return below / max(1, len(nums) - 1)

def _vx_case_score(item, all_items):
    minutes = _vx_percentile([x["minutes"] for x in all_items], item["minutes"], True)
    fdr = _vx_percentile([x["fdr"] for x in all_items], item["fdr"], False) if item["fdr"] is not None else 0.5
    proj_vals = [x["projection"] for x in all_items if x["projection"] is not None]
    xgi_vals = [x["xgi"] for x in all_items if x["xgi"] is not None]
    proj = _vx_percentile(proj_vals, item["projection"], True) if item["projection"] is not None and proj_vals else 0.5
    xgi = _vx_percentile(xgi_vals, item["xgi"], True) if item["xgi"] is not None and xgi_vals else 0.5
    output = (proj + xgi) / 2.0
    role_text = (item["role"] + " " + item["warning"]).lower()
    role_security = 0.75 if item["warning"] == "" else 0.25
    if any(token in role_text for token in ("secure", "starter", "nailed", "penalty", "set piece", "striker", "advanced")):
        role_security = max(role_security, 0.9)
    if any(token in role_text for token in ("rotation", "doubt", "bench", "suspended", "injur", "uncertain")):
        role_security = min(role_security, 0.2)
    return (
        0.28 * minutes
        + 0.16 * fdr
        + 0.24 * output
        + 0.12 * role_security
        + 0.20 * proj
    )
