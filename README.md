# FireCraft

FireCraft is an experiment with a browser built on Servo for Windows. I wanted to see if I could create a browser that would be noticeably better than Firefox in everyday use.

I used Servoshell as the basis and reworked the interface using egui/wgpu. The experiment ran into issues with video playback and compatibility with websites. Support for Media Source Extensions remained partial, and I didn’t get as far as a proper performance comparison. So I stopped there. I’m posting the source code for the record.

### Building on Windows x64

You’ll need Git, Python 3.11+, Node.js, uv, [the Rust version from the project](servo/rust-toolchain.toml) and the Visual Studio tools from [windows-build.vsconfig](windows-build.vsconfig), including MSVC, Windows SDK, LLVM/Clang and CMake.

```powershell
npm run build
npm start
```

The engine’s source code is located in `servo/`. It is based on [Servo commit f6c9dcd](https://github.com/servo/servo/commit/f6c9dcd1348867c9f6333ee14013c2ceb4124c2d). Servo’s licences and notices have been retained. Limitations of the video implementation are described in [MEDIA-SOURCE.md](MEDIA-SOURCE.md).
