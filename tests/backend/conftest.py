"""Shared fakes: a classifier and an LLM that behave like the real ones."""

import json

import pytest

from app.labels import LABELS


class FakeClassifier:
    """Returns a fixed label, or picks one from keywords in the text."""

    def __init__(self, label=None, confidence=0.9):
        self.label = label
        self.confidence = confidence
        self.calls = []

    def predict(self, text):
        self.calls.append(text)
        label = self.label
        if label is None:
            low = text.lower()
            label = ("kyc_update" if "kyc" in low else
                     "lottery" if "lottery" in low or "won" in low else
                     "genuine")
        rest = (1 - self.confidence) / (len(LABELS) - 1)
        probs = {l: (self.confidence if l == label else rest) for l in LABELS}
        return label, probs


def tool_use(name, tool_input, tool_id="t1"):
    return {"stopReason": "tool_use", "output": {"message": {"role": "assistant", "content": [
        {"toolUse": {"toolUseId": tool_id, "name": name, "input": tool_input}}]}}}


def final_answer(red_flags, summary="Looks like a scam.", llm_label="kyc_update", extra_text=""):
    body = json.dumps({"red_flags": red_flags, "summary": summary, "llm_label": llm_label})
    return {"stopReason": "end_turn", "output": {"message": {"role": "assistant", "content": [
        {"reasoningContent": {"reasoningText": {"text": "thinking..."}}},
        {"text": extra_text + body}]}}}


def text_answer(text):
    return {"stopReason": "end_turn", "output": {"message": {"role": "assistant", "content": [
        {"text": text}]}}}


class FakeLLM:
    """Replays scripted Bedrock Converse responses and records every request."""

    model_id = "fake-llm"

    def __init__(self, responses=None, error=None):
        self.responses = list(responses or [])
        self.error = error
        self.requests = []

    def converse(self, system, messages, tools):
        self.requests.append({"system": system, "messages": json.loads(json.dumps(messages)),
                              "tools": tools})
        if self.error:
            raise self.error
        if not self.responses:
            return final_answer(["Generic red flag"])
        return self.responses.pop(0)


@pytest.fixture
def fake_llm():
    return FakeLLM()
