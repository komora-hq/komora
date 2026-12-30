"""How long Komora waits for the AI service."""

import pytest
from ai_service import FakeAI

from komora.ai import AI
from komora.ai import AIUnavailable
from komora.settings import Settings


async def test_waits_for_a_model_as_long_as_it_is_told(ai: FakeAI, settings: Settings) -> None:
    ai.pause = 0.5
    patient = AI(settings.model_copy(update={"ai_timeout": 5}))
    hasty = AI(settings.model_copy(update={"ai_timeout": 0.1}))
    try:
        await patient.describe("Drill", "")
        await patient.vectors(["drill"])
        with pytest.raises(AIUnavailable, match="Timeout"):
            await hasty.describe("Drill", "")
        with pytest.raises(AIUnavailable, match="Timeout"):
            await hasty.vectors(["drill"])
    finally:
        await patient.close()
        await hasty.close()


def test_timeout_must_be_positive(settings: Settings) -> None:
    assert Settings.model_validate(settings.model_dump()).ai_timeout == 300
    with pytest.raises(ValueError, match="greater than 0"):
        Settings.model_validate(settings.model_dump() | {"ai_timeout": 0})
