# 发布到个人主页

用户要求发布或整理已发布目录时读取。课程笔记使用 `https://foolishdominator.github.io/lessons/`；播客与访谈笔记使用 `https://foolishdominator.github.io/podcast/`。两栏目的目录与主页使用同一份样式。

先确认所选视频的 `html` 检查点有效。使用主页仓库 `https://github.com/FoolishDominator/FoolishDominator.GitHub.io.git` 的检出。Codex Cloud 优先复用已挂载的主页仓库，将下文的 `output/homepage-site` 换成它的实际路径。始终在 VideoBook 根目录运行 Python。没有现成检出时再克隆到 `output/homepage-site`。核实主页仓库的拉取和推送远端均为上述仓库，确认本地 `main` 没有待推送的无关提交，再同步并准备发布：

```bash
python src/pipeline.py status <video_id> --mode book
git -C output/homepage-site remote -v
git -C output/homepage-site fetch origin
git -C output/homepage-site merge --ff-only origin/main
python src/publish.py <video_id> --site-repo output/homepage-site
git -C output/homepage-site diff main codex/publish-lessons --stat
git -C output/homepage-site push origin codex/publish-lessons:main
git -C output/homepage-site fetch origin
git -C output/homepage-site merge --ff-only origin/main
```

检出目录应位于 `main`，已有改动需要保留。只发布请求中的视频；用户明确要求全部发布时才用 `--all`。已有发布授权时无需重复询问。若脚本报告内容无变化，则无需推送；若报告待完成的发布分支，先核实该分支的内容与当前请求，再完成或恢复原发布。

上述命令默认发布到 Lessons。发布到 Podcast 时，发布命令加 `--section podcast`，检查和推送使用 `codex/publish-podcast` 分支：

```bash
python src/publish.py <video_id> --section podcast --site-repo output/homepage-site
git -C output/homepage-site diff main codex/publish-podcast --stat
git -C output/homepage-site push origin codex/publish-podcast:main
```

脚本在主页仓库创建对应栏目的发布提交，只更新所选栏目下的目录和笔记，保留主页、其他栏目与本地工作区。首次增加栏目时，补齐主页入口和现有目录页的主导航。发布 `book.html`、`book.md`、正文或 Markdown 引用的 `images/`、前端 `assets/` 及存在的 `transcript.corrected.txt`；相同的本地 Mermaid 库收敛到网站 `assets/vendor/` 下的内容哈希文件。原始字幕、任务状态、修改记录和媒体缓存不发布。公开目录只显示笔记，不展示生成器名称或宣传文案。

Podcast 使用独立的 `podcast/manifest.json`，每篇笔记保存在 `episodes/<video_id>/`。列表标题优先采用 `book.md` 的一级标题，按更新时间倒序排列；修改标题沿用已分配路径。Podcast 不使用课程归属，正文提供返回 Podcast 的入口。

用户要求按作者或节目新建页面时，加 `--series "matt pocock"`。发布脚本创建 `podcast/series/matt-pocock/` 专题页，在 Podcast 目录列出该专题，并在笔记正文补充返回专题的入口。`series` 与 `series_slug` 保存在 Podcast manifest 中；省略 `--series` 沿用已有归属。专题变更保留每篇笔记的网址，失去全部笔记的旧专题首页会移除。

```bash
python src/publish.py <video_id> --section podcast --series "matt pocock" --site-repo output/homepage-site
```

将所选笔记归入课程时，发布命令加 `--course "MIT 15.401 Finance Theory"`。`lessons/manifest.json` 是发布路径与归属的依据：`course` 保存课程名称，`course_slug` 保存首次分配的课程目录标识，`folder` 保存相对 `lessons/` 的笔记路径。课程笔记首次按 `courses/<course_slug>/ses-01/` 这类课时编号路径分配，没有 Ses 编号时使用视频 ID；新发布的独立笔记使用 `notes/<video_id>/`。后续修改标题沿用已有路径，省略 `--course` 沿用已有归属。每次发布重新生成 Lessons 课程目录与各课程的课时列表。

用户要求整理已有发布结构时，在同步主页 `main` 后运行 `python src/publish.py --migrate-layout --site-repo output/homepage-site`，再按上述步骤检查差异、推送并验证。此模式只读取已发布成品，保留其内容和更新时间，不要求本地视频检查点有效。脚本移除迁移前的笔记目录、失去全部课时的课程首页、未引用的图片和已替换的共享库。

网站只维护当前目录结构，不生成旧地址跳转或兼容副本。清理后验证从主页经所选栏目及课程目录（如适用）能到达笔记，Markdown 和订正字幕有下载入口，图片和脚本引用有效。

主页仓库通过 `main` 分支部署 GitHub Pages。推送和部署成功是两个不同结果；核实栏目列表、新笔记及其截图可以访问后，按[清理约定](cleanup.md)回收本次临时截图、下载媒体与工作文件，再交付。缺少 Git 元数据、远端或权限时保留本地成品和必要的恢复材料并说明阻碍。
