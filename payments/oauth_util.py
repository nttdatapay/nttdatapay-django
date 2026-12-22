"""
OAuth 2.0 client-credentials token retrieval, matching ntt-python-v2's
oauth_util.py / corePHP-v2's OAuthUtil.php.

POST {oauthUrl}?merchId={merchId}
Authorization: Basic base64(merchId:clientSecret)
"""

import base64

import requests


def get_access_token(oauth_url, merch_id, client_secret, timeout=30):
    credentials = base64.b64encode(f"{merch_id}:{client_secret}".encode()).decode()
    headers = {"Authorization": f"Basic {credentials}"}

    try:
        res = requests.post(f"{oauth_url}?merchId={merch_id}", headers=headers, timeout=timeout)
    except requests.RequestException as e:
        return {"success": False, "error": f"Request Error: {e}"}

    if res.status_code != 200:
        return {"success": False, "error": f"HTTP Error: {res.status_code}", "response": res.text}

    try:
        data = res.json()
    except ValueError:
        return {"success": False, "error": "Failed to parse JSON response", "response": res.text}

    if "access_token" not in data:
        return {"success": False, "error": "Access token not found in response", "response": res.text}

    return {
        "success": True,
        "access_token": data["access_token"],
        "token_type": data.get("token_type", "Bearer"),
        "expires_in": data.get("expires_in"),
    }
