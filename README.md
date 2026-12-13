[Uploading README.md…]()
# G-Launcher

Минималистичный лаунчер для Minecraft (Java Edition & Horizon Rust Edition) на Python + CustomTkinter.

## Возможности
- Анимированная заставка (`Global` → `G` → `G-Launcher`)
- Неофициальный (Offline) вход по умолчанию + опциональный вход через Microsoft (OAuth2 PKCE) в настройках
- Поддержка Vanilla, Fabric, Forge, ForgeOptiFine, OptiFine, NeoForge, Quilt и Minecraft Rust Edition (Horizon)
- Фирменное оформление **G-Craft** внутри игры (ресурспак + универсальный Java-агент для первого экрана загрузки и разблокировки сетевой игры)
- Быстрые многопоточные бэкапы миров и настроек (с авто-бэкапом изменённых миров и лимитом 2 ГБ)
- Собственный установщик (`G-Launcher-Installer.exe`) в едином дизайне

## Запуск из исходников
```bash
pip install -r requirements.txt
python asset_gen.py
python main.py
```
