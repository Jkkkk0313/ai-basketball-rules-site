# 云端发布步骤

本项目的入口文件为 `streamlit_app.py`。发布后会得到可由手机和电脑访问的 `*.streamlit.app` 网址。

1. 将本项目文件上传到一个 GitHub 仓库。建议将源码仓库设为私有；上传时不要包含 `.venv`、缓存、日志或密钥文件。
2. 登录 [Streamlit Community Cloud](https://share.streamlit.io/) 并连接 GitHub。私有仓库需要授权 Community Cloud 读取。
3. 创建应用，选择该仓库、`main` 分支，入口文件填写 `streamlit_app.py`。
4. 部署完成后，在应用设置的 Sharing 中将可见性设置为公开，随后复制 `*.streamlit.app` 链接分享。

网站版使用内置规则库，不连接模型 API。练习记录按浏览器会话隔离，不跨用户共享，也不长期保存。

