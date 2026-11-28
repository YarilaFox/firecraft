# FireCraft

FireCraft — эксперимент с браузером на Servo для Windows. Хотелось проверить, получится ли сделать браузер, который в повседневном использовании будет заметно лучше Firefox.

За основу взял Servoshell и переделал интерфейс на egui/wgpu. Эксперимент упёрся в воспроизведение видео и совместимость с сайтами. Поддержка Media Source Extensions осталась частичной, а до нормального сравнения производительности дело не дошло. На этом я остановился. Выкладываю исходники на память.

### Сборка на Windows x64

Понадобятся Git, Python 3.11+, Node.js, uv, [версия Rust из проекта](servo/rust-toolchain.toml) и инструменты Visual Studio из [windows-build.vsconfig](windows-build.vsconfig), включая MSVC, Windows SDK, LLVM/Clang и CMake.

```powershell
npm run build
npm start
```

Исходники движка находятся в `servo/`. За основу взята [ревизия Servo f6c9dcd](https://github.com/servo/servo/commit/f6c9dcd1348867c9f6333ee14013c2ceb4124c2d). Лицензии и уведомления Servo сохранены. Ограничения реализации видео описаны в [MEDIA-SOURCE.md](MEDIA-SOURCE.md).
