# KHETRA HQ — визуальная карта

Куб KHETRA: восемь комнат вокруг центрального диспетчера.

```mermaid
flowchart TB
 U[Владелец] --> H[KHETRA HQ — диспетчер]
 H <--> A[01 Архитектура]
 H <--> L[02 Лаборатория]
 H <--> D[03 Разработка]
 H <--> N[04 Аналитика]
 H <--> E[05 Экономика]
 H <--> B[06 Библиотека]
 H <--> C[07 Контроль]
 H <--> O[08 Операционная]
 A --> D
 L --> N
 N --> E
 D --> C
 C --> O
 O --> H
 B -. проверенные знания .- A
 B -. проверенные знания .- D
 B -. проверенные знания .- N
```

| Комната | Результат | Передача |
|---|---|---|
| Архитектура | Решения и ТЗ | Разработка, диспетчер |
| Лаборатория | Прототипы | Аналитика, архитектура |
| Разработка | Код и сборки | Контроль |
| Аналитика | Исследования | Экономика, архитектура |
| Экономика | Финансовые модели | Диспетчер, владелец |
| Библиотека | Проверенные знания | Всем комнатам |
| Контроль | Замечания и вердикт | Разработка, операционная |
| Операционная | Статусы и действия | Диспетчер, владелец |


## Product and production directions

These are not additional rooms or separate cubes. All directions use the same eight KHETRA rooms and shared dispatcher.

| Direction | Purpose | Main rooms |
|---|---|---|
| MEDIA STUDIO | Video and visual content | Laboratory, Analytics, Development, Control, Operations, Library |
| BOT FACTORY | Design and maintenance of bots | Architecture, Development, Control, Operations |
| BEAUTY COMPASS | Cosmetics assistant — separate product/pilot | Analytics, Economics, Development, Control |
| SALES | Sales and business analytics | Analytics, Economics, Operations |
| OPENERS | Separate creative universe | Library, Laboratory, MEDIA STUDIO with isolated project context |

OPENERS and SaniaFilm materials must remain in separate project spaces. Shared production templates may be reused without transferring canon, characters, or assets.

## Runtime status

The eight-room registry is implemented in `app/rooms.py`. `GET /api/rooms` returns the room catalog; `POST /api/dispatch` suggests one room using simple keyword rules. This is advisory routing only: it does not launch agents, move tasks between rooms, or execute work automatically. The eight rooms remain logical workspaces in one KHETRA system, not separate servers, databases, or independent cubes.
