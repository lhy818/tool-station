# 工具站 · 文件图片处理

纯静态工具站：图片压缩、格式转换、改尺寸 / 裁比例、旋转翻转、文字水印、文件校验（SHA-256 / SHA-1）。

## 特点

- **所有处理都在浏览器本地完成**（Canvas API / crypto.subtle），文件不上传到服务器，打开页面后断网也能用。
- 无登录、无上传接口、无后端文件存储。
- 大图自动限制画布最长边 4096px，避免内存溢出。

## 本地运行

```bash
pip install -r requirements.txt
bash start.sh
# 打开 http://localhost:9090/
```

## 部署（Altare）

与文件中转站同一套方式：Python 3.13，`pip install -r requirements.txt`，启动命令 `bash start.sh`，监听 `$PORT`。
