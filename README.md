# 教学设计与动画课件

这是一个用于中文教学课件的 Codex Skill，名为 `teaching-ppt-director`。从教师给出的目标和教材出发，设计学生如何观察、作答、核对和表达，再决定画面怎样变化。绘本、古诗词和一般课型分别组织。

## 试一试

附上课文、原书或已有课件，然后选择一句开始。

> 用 $teaching-ppt-director 读完这本绘本。先给我一年级教学设计，直接在聊天里写。每个问题都要有看得见的答案，注明在哪一幅图上能找到依据。

> 用 $teaching-ppt-director 做三首古诗联读课。作者生平要具体，词语合在三首之前。每首给一个趣味活动和对应朗诵片，先出含字封面。

> 用 $teaching-ppt-director 检查这份 PPT。标题自动出现，答案和底签一起出。让错误画面随纠正句换成正确画面，不要改动视频页。请返回新副本并说明检查范围。

## 内容与顺序

| 想解决的问题 | 阅读位置 |
|---|---|
| 怎么接住“先列要求、只看封面、继续制作、修订全套” | [技能入口](skills/teaching-ppt-director/SKILL.md) |
| 目标怎么落实到教学活动，绘本和古诗按什么顺序讲 | [教学设计](skills/teaching-ppt-director/references/lesson-design.md) |
| 如何从绘本原画到情景插图、提示词、视频分镜和字幕 | [画面与导入片](skills/teaching-ppt-director/references/art-and-video.md) |
| 怎样设计入页、逐次点击、重点变色、纠错、连线和前后页 | [动画编排](skills/teaching-ppt-director/references/motion.md) |
| 怎样用脚本检查问题、答案、底签与目标，给 PPTX 写入基础动画 | [使用工具](skills/teaching-ppt-director/references/tools.md) · [三页虚构案例](skills/teaching-ppt-director/references/demo.json) |
| 怎样检查整堂课和交付配套材料 | [验收与交付](skills/teaching-ppt-director/references/review.md) |

## 安装

在 Codex 中输入下面这句话。

> 请从 https://github.com/pancunzhi1124-pixel/teaching-ppt-director 的 skills/teaching-ppt-director 目录安装这个技能。

也可直接把 [teaching-ppt-director 目录](skills/teaching-ppt-director)完整复制到 `$CODEX_HOME/skills/` 下。未设置 CODEX_HOME 时通常放到 `~/.codex/skills/`。新开会话后输入 `$teaching-ppt-director`。若尚未发现，重启 Codex 后再试。

## 本地验证

在仓库根目录运行。检查示例只需要 Python 3.10 或更高版本。

~~~sh
python skills/teaching-ppt-director/scripts/lesson.py check skills/teaching-ppt-director/references/demo.json
~~~

可选的 PPTX 动画工具依赖 lxml。运行自动化测试还需要 python-pptx。测试会在临时目录生成只含文字的虚构文件。

~~~sh
python -m pip install lxml python-pptx
python -m unittest discover -s tests -v
~~~

技能包含可直接阅读的课堂方法和小型原生动画写入工具。制图、生成视频、渲染及真实放映取决于本机可用工具。没有捆绑第三方动画库、学生信息、实际教材、课件、教师反馈或个人设置。脚本不联网。公开仓库更新与个人规则保存需要单独授权。
