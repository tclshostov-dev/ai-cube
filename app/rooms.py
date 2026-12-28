"""KHETRA's eight logical work rooms and lightweight task dispatcher.

Rooms are organizational contexts inside one system, not separate agents or services.
Routing is advisory in this first version; it does not execute room workflows.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Room:
    id: str
    name: str
    purpose: str
    outputs: tuple[str, ...]


ROOMS = (
    Room("architecture", "Архитектура", "Решения, требования и технические задания", ("решение", "ТЗ")),
    Room("laboratory", "Лаборатория", "Гипотезы, эксперименты и прототипы", ("гипотеза", "прототип")),
    Room("development", "Разработка", "Код, интеграции и сборки", ("код", "изменение")),
    Room("analytics", "Аналитика", "Исследования, данные и проверка спроса", ("анализ", "выводы")),
    Room("economics", "Экономика", "Себестоимость, бюджеты и финансовые модели", ("расчёт", "сценарии")),
    Room("library", "Библиотека", "Проверенные знания, решения и проектные материалы", ("источник", "запись знаний")),
    Room("control", "Контроль", "Тестирование, качество, безопасность и Stop-Kran", ("проверка", "вердикт")),
    Room("operations", "Операционная", "Статусы, регламенты и контролируемые действия", ("статус", "операционный план")),
)

KEYWORDS = {
    "architecture": ("архитектур", "техническ", "требован", "структур", "спроект"),
    "laboratory": ("гипотез", "эксперимент", "прототип", "иде", "проверить иде"),
    "development": ("код", "разработ", "интеграц", "ошибк", "реализ"),
    "analytics": ("анализ", "рынок", "конкурент", "спрос", "метрик", "исслед"),
    "economics": ("стоим", "бюджет", "прибыл", "эконом", "себестоим", "окуп"),
    "library": ("найди в наших", "памят", "сохрани знан", "документ", "источник"),
    "control": ("тест", "проверк", "безопас", "качество", "аудит"),
    "operations": ("запусти", "статус", "развер", "деплой", "операцион"),
}


def list_rooms() -> list[dict[str, object]]:
    return [
        {
            "id": room.id,
            "name": room.name,
            "purpose": room.purpose,
            "outputs": list(room.outputs),
        }
        for room in ROOMS
    ]


def suggest_room(task: str) -> dict[str, object]:
    normalized = task.casefold()
    scores = {
        room_id: sum(1 for keyword in keywords if keyword in normalized)
        for room_id, keywords in KEYWORDS.items()
    }
    best_score = max(scores.values(), default=0)
    if best_score == 0:
        selected = "architecture"
        confidence = "low"
    else:
        winners = [room_id for room_id, score in scores.items() if score == best_score]
        selected = winners[0]
        confidence = "medium" if best_score == 1 else "high"

    room = next(room for room in ROOMS if room.id == selected)
    return {
        "room": {"id": room.id, "name": room.name},
        "confidence": confidence,
        "scores": scores,
        "execution": "not_started",
        "note": "Это предварительная маршрутизация. Комната не выполняет задачу автоматически.",
    }
