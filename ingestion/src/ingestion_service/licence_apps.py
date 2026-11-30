"""Draft licence applications, one per destination that needs a licence. Plain template, no AI.

The real forms and portals differ by authority (for Sweden, the Inspectorate of Strategic Products, ISP). Their
exact form fields are not public in machine-readable form, so this is a SIMULATED layout of the usual content.
The Export-control officer reviews, completes and submits it.
"""
from typing import Any

NOTE = ("SIMULATED DRAFT. The layout is a generic stand-in, not the authority's form. "
        "The Export-control officer must check, complete and submit it.")


def build_applications(pack: dict[str, Any]) -> list[dict[str, Any]]:
    exp = pack["export"]
    apps = []
    for route in exp["routes"]:
        if route.get("blocked") or route["licence"] in ("None expected", "Not available") or not route.get("authority"):
            continue
        products = exp["products"] or [{"name": "(not entered)", "description": ""}]
        lines = [f"# Draft licence application: {route['destination']}", "", f"> {NOTE}", "",
                 f"- Tender: {pack['title']}", f"- Licence type: {route['licence']}", f"- Authority: {route['authority']}",
                 f"- Destination: {route['destination']}", f"- End user: {exp['endUser'] or '(not entered)'}",
                 f"- Rule set: {exp['regime'] or 'not classified'}",
                 f"- First delivery: {exp['firstDelivery'] or '(not entered)'}",
                 f"- Apply by: {exp['submitBy'] or '(not worked out)'}", "", "## Goods"]
        lines += [f"- {p.get('name', '')}: {p.get('description', '')}" for p in products]
        lines += ["", "## List entries"]
        lines += [f"- {e.get('list', '')} {e.get('code', '')}: {e.get('reason', '')}" for e in exp["entries"]] or ["- (none yet)"]
        lines += ["", "## Suppliers and owners"]
        lines += [f"- {s['name']} ({s['country'] or '?'}), owner {s['owner'] or 'not stated'}" for s in pack["suppliers"]] or ["- (none entered)"]
        lines += ["", "## Basis", route["basis"], "", "## To complete before submitting",
                  "- End-use statement signed by the end user", "- Company registration and contact details",
                  "- Technical description of each item"]
        apps.append({"destination": route["destination"], "licence": route["licence"], "authority": route["authority"],
                     "simulated": True, "text": "\n".join(lines) + "\n"})
    return apps
