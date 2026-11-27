# 办公工具箱 Toolbox · 本地版

一个前后端都在本机跑的文件处理工具站，**文件不出机器**。

## 启动

```bash
cd toolbox
pip install fastapi uvicorn python-multipart pymupdf pikepdf pillow
python server.py
```

浏览器打开 http://127.0.0.1:8768/ 即可使用。

音视频剪辑（音频剪辑 / 视频剪辑 / 视频转 GIF / 提取音频）需要服务器装有 **ffmpeg**（PATH 或 `C:\ffmpeg\bin\ffmpeg.exe`），没装时页面调用会明确提示，其余工具不受影响。

## 功能（29 个）

| 分类 | 工具 |
|---|---|
| PDF | 合并 · 拆分 · 提取页 · 旋转 · 压缩 · 解密 · 加密 · 信息 |
| 转换 | 图片→PDF · PDF→图片 · 图片格式转换 · 图片缩放 |
| 压缩 | 图片压缩 · 打包 ZIP · 解压 ZIP |
| 文本 | 文本合并 · 格式转换（CSV↔JSON/MD）· 编码转换（UTF-8/GBK/UTF-16）· 清洗 · 字数统计 |
| 图片 | 文字水印 · 批量缩略图 |
| 实用 | 密码生成 · 文件哈希（MD5/SHA1/SHA256）· Base64 互转 |
| 音视频 | 音频剪辑 · 视频剪辑 · 视频转 GIF · 提取音频（需 ffmpeg） |

## 结构

```
toolbox/
├── server.py        # FastAPI 后端（全部 API）
└── static/
    └── index.html   # 前端单页（分类、工具卡、动态表单）
```

## 已验证

- 29 项 API 全量自动化实测通过（合并后页数、加密→解密回路、哈希对照、Base64 回路、压缩体积、CSV BOM 处理等）
- 前端 29 张工具卡渲染、分类过滤、工具页表单、文件上传→处理→下载链路实测通过

## 部署到局域网/公网（可选）

改 `server.py` 末尾的 `host="127.0.0.1"` 为 `0.0.0.0`（局域网可访问），公网上线需要域名、证书与反向代理，自行按公司流程操作。注意：开放访问前请确认文件上传是否符合你们的安全要求。

> AI生成

## Altare 部署

部署方式与 file-station 一致（GitHub 仓库 → Altare 应用）：

- 运行环境：Python 3.13
- 安装命令：`pip install -r requirements.txt`
- 启动命令：`bash start.sh`（uvicorn 监听 `0.0.0.0:$PORT`，端口由 Altare 通过 `PORT` 环境变量分配）
- 必须设置环境变量 `FILE_PASSWORD`（登录：用户名留空、密码填这个值）。不设或设为空时全站返回 401，无法访问。

注意：

- 音视频 4 个工具（音频剪辑 / 视频剪辑 / 视频转 GIF / 提取音频）需要 ffmpeg，Altare 上没有，调用会提示「服务器未安装 ffmpeg」，其余 25 个工具正常使用。
- 本站是服务端处理：文件会上传到 Altare 服务器（斯德哥尔摩机房）处理，处理完即返回，临时文件用后即删、启动时清空。敏感办公文档请自行评估是否适合上传。
- 应用本地文件在重新部署后会清空，不要当长期存储。
