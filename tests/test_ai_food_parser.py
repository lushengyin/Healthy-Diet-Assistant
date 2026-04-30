import uuid
from collections.abc import AsyncGenerator, Generator
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from app.ai.food_parser import FoodParserService, build_food_parser_prompt
from app.ai.llm_provider import LLMProvider
from app.core.deps import get_current_subscription, get_current_user, get_db
from app.main import app
from app.models.food_record import FoodRecord
from app.models.subscription import Subscription
from app.models.user import User
from app.schemas.ai_response import FoodParserOutput


def make_ai_response() -> dict[str, Any]:
    return {
        "foods": [
            {
                "name": "宫保鸡丁",
                "amount": "1份",
                "calories_est": 350,
                "protein_est": 25,
                "carbs_est": 10,
                "fat_est": 22,
                "fiber_est": 1,
                "tags": ["高蛋白", "辣"],
                "health_note": "花生含油较多",
            },
            {
                "name": "米饭",
                "amount": "1碗",
                "calories_est": 200,
                "protein_est": 4,
                "carbs_est": 44,
                "fat_est": 0.5,
                "fiber_est": 0.5,
                "tags": ["主食"],
            },
        ],
        "total_nutrition": {
            "calories": 550,
            "protein": 29,
            "carbs": 54,
            "fat": 22.5,
            "fiber": 1.5,
        },
        "feedback": {
            "summary": "午餐有鸡肉和米饭，整体合理",
            "suggestion": "可以加一份蔬菜增加纤维",
        },
        "confidence": 0.85,
        "need_clarification": False,
    }


class TestBuildFoodParserPrompt:
    def test_includes_raw_text(self) -> None:
        prompt = build_food_parser_prompt("吃了宫保鸡丁", "lunch")
        assert "宫保鸡丁" in prompt
        assert "午餐" in prompt

    def test_snack_label(self) -> None:
        prompt = build_food_parser_prompt("吃了苹果", "snack")
        assert "加餐" in prompt

    def test_unknown_meal_type(self) -> None:
        prompt = build_food_parser_prompt("吃了一些东西", "unknown")
        assert "正餐" in prompt


class TestFoodParserService:
    @pytest.mark.asyncio
    async def test_parse_when_not_configured(self) -> None:
        provider = LLMProvider(api_key="", api_base="")
        service = FoodParserService(provider=provider)
        result = await service.parse("吃了苹果", "snack")
        assert result["ai_success"] is False
        assert result["parsed_foods"] is None
        assert result["nutrition"] is None

    @pytest.mark.asyncio
    async def test_parse_successful(self) -> None:
        provider = LLMProvider(
            api_key="test-key", api_base="https://test.api"
        )
        raw_response = make_ai_response()
        raw_response["_log"] = {
            "scene": "food_parser",
            "model_name": "test-model",
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "latency_ms": 500,
            "request_payload": {},
            "response_payload": {},
            "success": True,
            "error_message": None,
        }

        provider.generate_json = AsyncMock(return_value=raw_response)  # type: ignore[method-assign]
        service = FoodParserService(provider=provider)
        result = await service.parse("吃了宫保鸡丁和米饭", "lunch")

        assert result["ai_success"] is True
        assert result["parsed_foods"] is not None
        assert len(result["parsed_foods"]) == 2
        assert result["nutrition"] is not None
        assert result["nutrition"]["calories"] == 550
        assert result["nutrition"]["feedback"]["summary"]
        assert result["calories_est"] == 550
        assert result["protein_est"] == 29
        assert result["ai_confidence"] == 0.85
        assert result["ai_log"] is not None

    @pytest.mark.asyncio
    async def test_parse_validation_error_retries(self) -> None:
        provider = LLMProvider(
            api_key="test-key", api_base="https://test.api"
        )

        # First call returns invalid JSON (no foods key)
        invalid = {"some_other_field": "not valid", "_log": {"scene": "test"}}
        # Second call returns valid
        valid = make_ai_response()
        valid["_log"] = {"scene": "test"}

        provider.generate_json = AsyncMock(side_effect=[invalid, valid])  # type: ignore[method-assign]
        service = FoodParserService(provider=provider)
        result = await service.parse("吃了宫保鸡丁", "lunch")

        assert result["ai_success"] is True
        assert result["parsed_foods"] is not None
        assert provider.generate_json.call_count == 2

    @pytest.mark.asyncio
    async def test_parse_both_attempts_fail_fallback(self) -> None:
        provider = LLMProvider(
            api_key="test-key", api_base="https://test.api"
        )

        provider.generate_json = AsyncMock(return_value={"_not": "valid"})  # type: ignore[method-assign]
        service = FoodParserService(provider=provider)
        result = await service.parse("吃了宫保鸡丁", "lunch")

        assert result["ai_success"] is False
        assert result["parsed_foods"] is None
        assert provider.generate_json.call_count == 2

    @pytest.mark.asyncio
    async def test_parse_network_error_fallback(self) -> None:
        provider = LLMProvider(
            api_key="test-key", api_base="https://test.api"
        )

        provider.generate_json = AsyncMock(side_effect=RuntimeError("Network error"))  # type: ignore[method-assign]
        service = FoodParserService(provider=provider)
        result = await service.parse("吃了苹果", "snack")

        assert result["ai_success"] is False
        assert result["parsed_foods"] is None
        assert result["ai_log"] is None


class TestFoodParserOutput:
    def test_valid_output_passes(self) -> None:
        data = make_ai_response()
        output = FoodParserOutput.model_validate(data)
        assert output.confidence == 0.85
        assert len(output.foods) == 2
        assert output.total_nutrition.calories == 550
        assert output.feedback.summary is not None
        assert output.feedback.suggestion is not None

    def test_invalid_output_raises(self) -> None:
        with pytest.raises(Exception):
            FoodParserOutput.model_validate({"foods": "not a list"})

    def test_empty_foods_valid(self) -> None:
        data = make_ai_response()
        data["foods"] = []
        output = FoodParserOutput.model_validate(data)
        assert output.foods == []


@pytest.fixture
def mock_db_session() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def override_deps_custom(
    mock_db_session: AsyncMock, test_user: User
) -> Generator[None, None, None]:
    async def override_get_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db_session

    async def override_get_current_user() -> User:
        return test_user

    async def override_get_current_subscription() -> Subscription:
        now = datetime.now(timezone.utc)
        return Subscription(
            id=uuid.uuid4(),
            user_id=test_user.id,
            plan="free",
            status="active",
            started_at=now,
            expires_at=None,
            created_at=now,
            updated_at=now,
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_current_subscription] = override_get_current_subscription
    yield
    app.dependency_overrides.clear()


class TestCreateFoodRecordWithAI:
    @pytest.mark.asyncio
    async def test_create_record_triggers_ai_parsing(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps_custom: None,
    ) -> None:
        async def _mock_refresh(instance: object) -> None:
            if isinstance(instance, FoodRecord):
                now = datetime.now(timezone.utc)
                instance.id = uuid.uuid4()
                instance.created_at = now
                instance.updated_at = now

        mock_db_session.refresh.side_effect = _mock_refresh

        with patch(
            "app.api.v1.food_records.food_parser.parse",
            new_callable=AsyncMock,
        ) as mock_parse:
            mock_parse.return_value = {
                "parsed_foods": [{"name": "宫保鸡丁"}],
                "nutrition": {
                    "calories": 350,
                    "protein": 25,
                    "carbs": 10,
                    "fat": 22,
                    "fiber": 1,
                    "feedback": {"summary": "测试总结", "suggestion": "测试建议"},
                },
                "calories_est": 350.0,
                "protein_est": 25.0,
                "carbs_est": 10.0,
                "fat_est": 22.0,
                "fiber_est": 1.0,
                "health_score": None,
                "ai_confidence": 0.85,
                "ai_log": {
                    "scene": "food_parser",
                    "model_name": "test-model",
                    "prompt_tokens": 100,
                    "completion_tokens": 50,
                    "latency_ms": 500,
                    "request_payload": {},
                    "response_payload": {},
                    "success": True,
                    "error_message": None,
                },
                "ai_success": True,
            }

            resp = await async_client.post(
                "/api/v1/food-records",
                headers={"Authorization": "Bearer fake_token"},
                json={"raw_text": "吃了宫保鸡丁", "meal_type": "lunch"},
            )

            assert resp.status_code == 201
            data = resp.json()
            assert data["raw_text"] == "吃了宫保鸡丁"
            assert data["calories_est"] == 350.0
            assert data["ai_confidence"] == 0.85
            assert data["feedback"] is not None
            assert data["feedback"]["summary"] == "测试总结"
            assert data["feedback"]["suggestion"] == "测试建议"

            mock_parse.assert_called_once_with("吃了宫保鸡丁", "lunch")
            # Two db.add calls: one for record, one for ai_call_log
            assert mock_db_session.add.call_count >= 2

    @pytest.mark.asyncio
    async def test_create_record_ai_fails_still_creates(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps_custom: None,
    ) -> None:
        async def _mock_refresh(instance: object) -> None:
            if isinstance(instance, FoodRecord):
                now = datetime.now(timezone.utc)
                instance.id = uuid.uuid4()
                instance.created_at = now
                instance.updated_at = now

        mock_db_session.refresh.side_effect = _mock_refresh

        with patch(
            "app.api.v1.food_records.food_parser.parse",
            new_callable=AsyncMock,
        ) as mock_parse:
            mock_parse.return_value = {
                "parsed_foods": None,
                "nutrition": None,
                "calories_est": None,
                "protein_est": None,
                "carbs_est": None,
                "fat_est": None,
                "fiber_est": None,
                "health_score": None,
                "ai_confidence": None,
                "ai_log": None,
                "ai_success": False,
            }

            resp = await async_client.post(
                "/api/v1/food-records",
                headers={"Authorization": "Bearer fake_token"},
                json={"raw_text": "吃了宫保鸡丁", "meal_type": "lunch"},
            )

            assert resp.status_code == 201
            data = resp.json()
            assert data["raw_text"] == "吃了宫保鸡丁"
            assert data["calories_est"] is None
            assert data["feedback"] is None
