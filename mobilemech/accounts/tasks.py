import requests
from celery import shared_task

from .models import PushToken

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"


@shared_task(
    autoretry_for=(requests.RequestException,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def send_push_notification(user_id: str, title: str, body: str, data: dict | None = None):
    """Sends a push notification to every device registered for user_id.

    Generic and reusable — callers (job status changes, application review
    outcomes, etc.) pass their own title/body/data rather than this task
    knowing about job or application specifics.
    """
    tokens = list(PushToken.objects.filter(user_id=user_id))
    if not tokens:
        return

    messages = [
        {
            "to": t.expo_push_token,
            "title": title,
            "body": body,
            "data": data or {},
            "sound": "default",
            "priority": "high",
            "channelId": "default",
        }
        for t in tokens
    ]

    # Expo accepts up to 100 messages per request; our per-user fan-out
    # will essentially never hit that, but chunk defensively anyway.
    for i in range(0, len(messages), 100):
        chunk = messages[i : i + 100]
        response = requests.post(
            EXPO_PUSH_URL,
            json=chunk,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=10,
        )
        response.raise_for_status()
        _cleanup_dead_tokens(chunk, response.json().get("data", []))


def _cleanup_dead_tokens(sent_chunk: list[dict], results: list[dict]):
    """Deletes PushToken rows Expo reports as DeviceNotRegistered.

    Expo's response array is positional, matching the order of the
    request chunk, so we zip them together to know which token each
    result belongs to.
    """
    for message, result in zip(sent_chunk, results):
        if result.get("status") == "error" and result.get("details", {}).get("error") == "DeviceNotRegistered":
            PushToken.objects.filter(expo_push_token=message["to"]).delete()