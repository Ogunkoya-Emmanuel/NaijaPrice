"""Claude-written explanations, with a fake client (no real API calls, no cost)."""
import httpx
import anthropic
import pytest
from types import SimpleNamespace
from app.services import ai_explainer

ARGS = dict(
    commodity="Beans Brown", current_price=1345.0, forecast_pct=4.2, direction="up",
    confidence=64.0, buying_advice="buy_now", is_harvest=False, is_lean=True,
    fuel_trend="rising", fx_trend="stable", dominant_driver="lean_season",
)


class FakeMessages:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.reply)])


@pytest.fixture()
def fake_claude(monkeypatch):
    def install(reply=None, error=None):
        messages = FakeMessages(reply, error)
        monkeypatch.setattr(ai_explainer.settings, "anthropic_api_key", "test-key")
        monkeypatch.setattr(ai_explainer, "_client", SimpleNamespace(messages=messages))
        return messages
    return install


def test_uses_claude_reply_and_sends_the_facts(fake_claude):
    msgs = fake_claude(reply="Beans Brown is heading up about 4% next month as lean season tightens supply. Buy now at N1,345 if you can.")
    text = ai_explainer.get_forecast_explanation(**ARGS)
    assert text.startswith("Beans Brown is heading up")
    call = msgs.calls[0]
    assert call["model"] == ai_explainer.settings.claude_model
    assert "2 short" in call["system"]
    facts = call["messages"][0]["content"]
    assert "Beans Brown" in facts and "N1,345" in facts and "lean season" in facts


def test_falls_back_to_template_when_claude_times_out(fake_claude):
    fake_claude(error=anthropic.APITimeoutError(request=httpx.Request("POST", "https://api.anthropic.com")))
    text = ai_explainer.get_forecast_explanation(**ARGS)
    assert "Beans Brown" in text and "lean season" in text   # template wording


def test_falls_back_when_reply_is_empty(fake_claude):
    fake_claude(reply="   ")
    assert "Beans Brown" in ai_explainer.get_forecast_explanation(**ARGS)


def test_no_key_means_no_api_call(monkeypatch):
    monkeypatch.setattr(ai_explainer.settings, "anthropic_api_key", "")
    monkeypatch.setattr(ai_explainer, "_client", None)
    text = ai_explainer.get_forecast_explanation(**ARGS)
    assert "Beans Brown" in text and ai_explainer._client is None
