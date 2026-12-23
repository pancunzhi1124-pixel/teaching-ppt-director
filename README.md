# 教学设计与动画课件

这是一个用于中文教学课件的 Codex Skill，名为 `teaching-ppt-director`。从教师给出的目标和教材出发，设计学生如何观察、作答、核对和表达，再决定画面怎样变化。绘本、古诗词和一般课型分别组织。

**已附带动画资源。** 完整目录内有 23 组上游模板、60 组教学扩展，共 88 个 PPTX 参考件、23 段原模板视频预览和 59 种切换设置。第 22 组以静态排版为主。第 2、11、17、19 组可选多个版本。

- [按编号取样和绑定动画](skills/teaching-ppt-director/references/effects.md) · [按用途查效果](skills/teaching-ppt-director/assets/ppt-effects/docs/动效扩展/使用说明.md) · [来源与使用范围](skills/teaching-ppt-director/assets/ppt-effects/NOTICE.md)
- [下载完整仓库 ZIP](https://github.com/pancunzhi1124-pixel/teaching-ppt-director/archive/refs/heads/main.zip)。解压后双击 skills/teaching-ppt-director/assets/ppt-effects/动画效果库.html，可离线搜索、逐步预览、下载参考件或复制调用语。GitHub 网页直接查看 HTML 文件时显示源码。
- **部分上游资源限非商业用途。** 工作台的 16–23 组及 1–23 组预览等适用 [PolyForm Noncommercial 1.0.0](skills/teaching-ppt-director/assets/ppt-effects/docs/upstream-1.1.2/LICENSE)。原 1–15 组参考件适用 [MIT](skills/teaching-ppt-director/assets/ppt-effects/docs/upstream-mit/LICENSE)。教学扩展使用公开示意图标，保留原动画时序，正式制作时换用本课素材。

## 让动画跟着这节课走

先通读整节课，找到学生该观察、猜测、验证、朗读或开口表达的地方，再决定画面怎样变、何时停、何时由老师接着点。即使素材一样，教学目的也会改变动作。例如同一只纸船过桥，练复述时可以让船一口气穿过桥洞。练预测时让船暂时消失，等孩子指出出口并说出理由，老师再点一下让船出现。

[课堂节奏与动画编排](skills/teaching-ppt-director/references/motion.md)说明如何从内容决定动作和图层。准备一堂新课只需提供这堂课的材料与目标。

## 让子智能体并行生图

正式制作时把这段和本课要求一起发给助手。只想先看封面时，先单独提出封面要求。

> 用 $teaching-ppt-director 制作这份课件。我明确要求使用子智能体并行分工。样张和画风已定后，按场景把独立素材分给多个能生图的子智能体。先启动可并行的首批任务，再等结果。每组实际生图并交回文件。主线程同步完成独立任务，按回执报告启动组数、分工和已验收图片数，最后统一合并并连放检查。若无法并行生图，请说清限制和实际做法。

查看[批量生图的分工与验收](skills/teaching-ppt-director/references/parallel.md)。分成多组后，生图服务仍可能排队。更换模型不会自动开放并发，实际能力取决于当前客户端、授权和可用的生图工具。可参阅 [OpenAI 子智能体说明](https://learn.chatgpt.com/docs/agent-configuration/subagents)。

可先做[不实际出图的分发演练](tests/parallel.md)，检查子任务是否真的启动。已安装旧版的电脑可先发送下面这句，更新后在新会话中使用上面的制作指令。

> 请从 https://github.com/pancunzhi1124-pixel/teaching-ppt-director 的 main 分支安装或更新 skills/teaching-ppt-director 到本机当前客户端使用的技能目录。先检查现有版本，保留本机自定义内容和设置。核实 SKILL.md 已包含批量生图的子智能体分工步骤，references/parallel.md 可读，默认调用语明确要求并行分工。只更新本机这个技能，不改全局配置，不启用仓库同步，不上传文件。完成后告诉我是否需要新开会话。

## 试一试

> 用 $teaching-ppt-director 调用内置的 712 错图纠正、720 答案底签同步、732 时间轴。先各给我一份能放映的演示副本，说明每次点击发生什么。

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

## 换电脑后如何验证

整个技能目录约 188 MiB，包含 assets、scripts、references、agents 和 SKILL.md 等文件。无须安装原工作台。其他客户端需要具备读取文件和运行 Python 的能力才能自动改写 PPTX。仅阅读说明与离线预览不需要 Python。写入教学动画用 Python 3.10+ 与 lxml。可选的 Office 接口需要 Windows 桌面版 PowerPoint。

在技能目录运行以下命令。新环境缺少 lxml 时先用 python -m pip install -r requirements.txt 安装。

~~~sh
python scripts/effects.py doctor
python scripts/effects.py list 时间轴
python scripts/effects.py sample --effect 712 --out 纠错演示.pptx
~~~

## 本地验证

在仓库根目录运行。检查示例只需要 Python 3.10 或更高版本。

~~~sh
python skills/teaching-ppt-director/scripts/lesson.py check skills/teaching-ppt-director/references/demo.json
~~~

可选的 PPTX 动画工具依赖 lxml。运行自动化测试还需要 python-pptx。测试在临时目录处理示例副本，并比对 60 组教学配方重新绑定后的时序、对象和切换。

~~~sh
python -m pip install lxml python-pptx
python -m unittest discover -s tests -v
~~~

制图、生成视频、渲染及真实放昷取决于本机可用工具。随包动画示例不含个人课堂文件、学生信息、教师反馈或个人设置。核心脚本离线工作。新课件和反馈不会上传。

## 让改稿反馈持续改善课件

每轮制作先读[已验证的经验](skills/teaching-ppt-director/references/experience.json)。改完本次成品后，助手将用户反馈提炼为适用条件、做法和检查方法，按原键修订，去掉重复项和当次专用信息。默认离线。明确授权并在本机配置后，可通过[持续改进流程](skills/teaching-ppt-director/references/evolution.md)向指定仓库同步匿名规则。此流程在处理任务时运行，不监控其他聊天。

投影上默认保留问题、选项和作答依据，等学生回答后再显示结论。计划工具支持初始可见对象、独立选项校验及轻移、缩放、强调等文字动作。参见[工具和示例](skills/teaching-ppt-director/references/tools.md)。
