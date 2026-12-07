# Wulabel 官网

https://wulabel.xiaowuiot.com 的静态页面。

- `index.html` 首页，`guide.html` 使用教程
- 教程由 `build-guide.ps1` 从 Wulabel 仓库的 `docs/使用教程-详细版.md` 生成
- 发布：推到 main 分支，GitHub Pages 自动上线（域名见 `CNAME`）
- 下载按钮：中文页走 Gitee 发行版（国内快），其他语言页由 `build-i18n.py` 换成 GitHub 发行版；历史版本都链到 GitHub 发行版
