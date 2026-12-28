from app.rooms import list_rooms, suggest_room


def test_room_registry_contains_eight_unique_rooms():
    rooms = list_rooms()

    assert len(rooms) == 8
    assert len({room["id"] for room in rooms}) == 8


def test_dispatch_suggests_economics_for_profitability_question():
    result = suggest_room("Проведи анализ экономики и рассчитай прибыльность продукта")

    assert result["room"]["id"] == "economics"
    assert result["execution"] == "not_started"


def test_dispatch_marks_ambiguous_task_as_low_confidence():
    result = suggest_room("Привет, что нового?")

    assert result["confidence"] == "low"
    assert result["execution"] == "not_started"
