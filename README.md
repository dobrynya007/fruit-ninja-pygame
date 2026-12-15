# Fruit Ninja (Pygame)

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![Pygame](https://img.shields.io/badge/Pygame-2.5%2B-green)

Аркадный клон игры **Fruit Ninja** на Python и Pygame без внешних картинок и шрифтов — вся графика генерируется и кэшируется при запуске.

## Особенности

- **Процедурная графика и кэширование:** деревянный фон, целые фрукты, половинки с мякотью и бомбы с искрящимся фитилём создаются один раз при старте.
- **Плавная физика и точные разрезы:** движение привязано к `dt` (delta time), а попадание проверяется пересечением отрезка движения мыши с окружностью фрукта.
- **Игровые механики:** система комбо (3+ фрукта за взмах), потеря жизни за пропуск фрукта, пауза, брызги сока, тряска экрана при взрыве бомбы и сохранение рекорда в `highscore.json`.

## Установка и запуск

```bash
git clone [https://github.com/dobrynya007/fruit-ninja-pygame.git](https://github.com/dobrynya007/fruit-ninja-pygame.git)
cd fruit-ninja-pygame
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 fruit.py
```

## Управление

- **Движение мышью** — разрезание фруктов.
- **Клик мышью / Space / Enter** — старт и перезапуск игры.
- **P / Esc** — пауза.
