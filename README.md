# 知音楼存图

macOS 12 及以上，需先登录 Mac 知音楼。安装包内置 Apple Silicon 和 Intel 运行环境，使用本地临时签名，未经 Apple 公证。请仅从可信私有仓库获取，遵循本机安全策略。

## 安装

需要 Git 和本仓库读取权限。使用已经登录 GitHub 的终端运行

```sh
git clone --depth 1 https://github.com/wuchengfeng/yach-photos.git
cd yach-photos
./install.command
```

安装到 ~/Applications。更新时退出存图应用，在仓库执行 `git pull --ff-only && ./install.command`。

## 使用

打开知音楼聊天，点浮窗「批量存图」，选择一组或多张后保存到 ~/Downloads/知音楼图片。自动定位依赖客户端最近的会话切换日志，请核对会话名。定位失败可重新切换会话或手动筛选。相同会话、同一人连续发送且相隔不超过两分钟的图片会分组。

只读本机已登录账号近 30 天可读取的消息，不受工作台会话范围影响。仅从知音楼静态资源服务获取图片，临时缓存和缩小的预览在正常退出时清理。不连接工作台、AI、报告服务或业务数据库。请妥善管理下载的文件。

仅按 fileOriginUrl 下载，按消息提供的有效 fileSize 校验字节数。保存时保持原始字节，不转码。无法排除发送端或平台已压缩。原图与缩略图地址相同、已知缩放参数、大小不符、超过 64 MB 或格式不支持时不保存。只有缩略图、未同步或链接过期的消息可能无法列出或下载。同名文件内容不一致时不覆盖。

## 开发

安装 uv、Python 3 和 Xcode 命令行工具。运行 `./build.sh` 重新打包，运行 `PYTHONPATH=src python3 -m unittest discover -s tests` 测试保存逻辑。内置 Python、dfindexeddb、cramjam 的许可文件随应用分发。
