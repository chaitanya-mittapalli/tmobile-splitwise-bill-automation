"""
Posts expenses to Splitwise via the REST API.
Requires SPLITWISE_API_KEY env var (get from dev.splitwise.com).
"""

import os
import requests
from pathlib import Path


_BASE_URL = "https://secure.splitwise.com/api/v3.0"


def _headers() -> dict:
    api_key = os.environ.get("SPLITWISE_API_KEY", "")
    if not api_key:
        raise RuntimeError("SPLITWISE_API_KEY env var is not set")
    return {"Authorization": f"Bearer {api_key}"}


def get_current_user_id() -> int:
    """Returns your Splitwise user ID — useful for initial config setup."""
    resp = requests.get(f"{_BASE_URL}/get_current_user", headers=_headers(), timeout=10)
    resp.raise_for_status()
    return resp.json()["user"]["id"]


def get_group_id_by_name(name: str) -> int | None:
    """Find a group ID by name — useful for initial config setup."""
    resp = requests.get(f"{_BASE_URL}/get_groups", headers=_headers(), timeout=10)
    resp.raise_for_status()
    for group in resp.json()["groups"]:
        if group["name"].lower() == name.lower():
            return group["id"]
    return None


def post_expense(
    group_id: str | int,
    paid_by_user_id: str | int,
    owed_by_user_id: str | int,
    amount: float,
    description: str,
    receipt_path: Path | None = None,
    dry_run: bool = False,
) -> dict:
    """
    Post a single expense where paid_by_user_id paid the full amount
    and owed_by_user_id owes 100% of it.
    """
    if dry_run:
        print(f"[DRY RUN] Would post expense:")
        print(f"  Description : {description}")
        print(f"  Amount      : ${amount:.2f}")
        print(f"  Group       : {group_id}")
        print(f"  Paid by     : {paid_by_user_id}")
        print(f"  Owed by     : {owed_by_user_id}")
        print(f"  Receipt     : {receipt_path}")
        return {"expense": {"id": "DRY_RUN"}}

    data = {
        "cost": f"{amount:.2f}",
        "description": description,
        "group_id": str(group_id),
        "currency_code": "USD",
        "split_equally": "false",
        f"users__{0}__user_id": str(paid_by_user_id),
        f"users__{0}__paid_share": f"{amount:.2f}",
        f"users__{0}__owed_share": "0.00",
        f"users__{1}__user_id": str(owed_by_user_id),
        f"users__{1}__paid_share": "0.00",
        f"users__{1}__owed_share": f"{amount:.2f}",
    }

    if receipt_path and Path(receipt_path).exists():
        with open(receipt_path, "rb") as f:
            files = {"receipt": (Path(receipt_path).name, f, "image/png")}
            resp = requests.post(
                f"{_BASE_URL}/create_expense",
                headers=_headers(),
                data=data,
                files=files,
                timeout=30,
            )
    else:
        resp = requests.post(
            f"{_BASE_URL}/create_expense",
            headers=_headers(),
            data=data,
            timeout=30,
        )

    resp.raise_for_status()
    result = resp.json()
    if result.get("errors") and result["errors"]:
        raise RuntimeError(f"Splitwise API error: {result['errors']}")
    # API returns "expenses" (list) — normalize to single expense dict
    if "expenses" in result and result["expenses"]:
        return {"expense": result["expenses"][0]}
    return result
